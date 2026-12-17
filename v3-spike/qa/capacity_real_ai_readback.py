"""Independent replay-free readback of completed real-model LAB cases.

No target, model calls, admission issuance, workflow submission or memory
insertion. Readback is intentionally separate from the positive campaign.
"""
import asyncio,json,os,re,sqlite3
from pathlib import Path
from contextlib import closing
from ai_invocation_ledger import InvocationLedger
from autonomous_resolution_memory import catalog_for_run,load
from capacity_product_transport import collect
from enterprise_context import digest
from worker.v3_autonomous_contract import FIELDS,validate_capacity_result

def require_dispatch_proofs(report):
    """Reject omitted durable recovery proofs before opening any runtime stores."""
    keys=("dispatch_journal","dispatch_reconciliation","dispatch_checkpoint")
    recovered=[case for case in report["cases"] if case["status"]=="RECOVERED"]
    if type(report["recovered"]) is not int or report["recovered"]!=len(recovered):
        raise ValueError("inconsistent recovered case count")
    for case in recovered:
        if any(type(case.get(key)) is not dict or not case[key] for key in keys):
            raise ValueError("missing durable recovery proof")
    for case in report["cases"]+report["negative_cases"]+report["recurrences"]:
        if case["status"]!="RECOVERED" and any(key in case for key in keys):
            raise ValueError("unexpected recovery proof for non-recovered case")


def readback(root,path,read_context,read_policy,verify,*,clock_root,source_sha):
    report=json.loads(Path(path).read_text())
    assert report["source_sha"]==source_sha and report["classification"]=="V3_CAPACITY_REAL_AI_CAMPAIGN"
    assert report["result"]=="PASS_CONDITIONAL_CAMPAIGN" and report["learned"]==report["recovered"]
    require_dispatch_proofs(report)
    assert len(report["cases"])==3 and len(report["negative_cases"])==3 and report["negative_escalated"]==3
    # The ledger and its tables must already exist. Never let a missing store
    # appear successful by initializing an empty database during readback.
    assert report["canonical_ledger"] is True and not (root/"enterprise-e2").exists()
    db=clock_root/"enterprise-e2"/"world.sqlite3"
    assert db.is_file()
    def counts():
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as conn:
            conn.execute("PRAGMA query_only=ON")
            tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            required={"ai_invocation_reviews","ai_decision_handoffs"}
            assert required<=tables
            if report["recovered"]:assert "measured_resolution_memory" in tables
            return {t:conn.execute("SELECT COUNT(*) FROM "+t).fetchone()[0] if t in tables else 0
                for t in ("ai_invocation_reviews","ai_decision_handoffs","measured_resolution_memory")}
    before=counts()
    ledger=InvocationLedger(str(clock_root))
    from autonomous_dispatch import CapacityDispatch
    dispatch=CapacityDispatch(ledger.clock)
    journal_rows=[]
    from capacity_real_ai import ledger_snapshot
    snapshot=ledger_snapshot(ledger)
    prior=report["prior_reviews"]
    assert all(snapshot.get(ident)==value for ident,value in prior.items())
    assert len(report["recurrences"])==3
    assert set(snapshot)==set(prior)|{c["review"]["review_id"] for c in report["cases"]+report["negative_cases"]+report["recurrences"]}
    results=[]
    from periodic_incident_detector import validate_capacity_detection,verify_capacity_detection_witness
    from policy.lab_autonomy import CAPACITY_SCOPES
    for case in report["cases"]+report["negative_cases"]+report["recurrences"]:
        review=case["review"];ident=review["review_id"];rid=case["original_run_id"]
        saved=ledger.read(ident);decision=ledger.read_decision(ident)
        _,detected_context=read_context(rid)
        phases={}
        for row in detected_context["verified_signals"]:
            sig=row["signal"]
            assert sig["source"]=="event:lab-capacity-live-probe"
            value=json.loads(sig["enterprise"]["message"])
            assert value["p"] not in phases
            phases[value["p"]]=value
        assert set(phases)=={"baseline","fault"}
        detection=validate_capacity_detection(case["detection"],phases["baseline"],phases["fault"])
        assert detection["incident_type"]==case["incident_type"]
        witness=verify_capacity_detection_witness(detection,case["detection_witness"],read_context,rid,CAPACITY_SCOPES[case["incident_type"]][1])
        assert witness["run_id"] not in review["run_ids"]
        assert catalog_for_run(ledger.clock,witness["run_id"])["cases"]==[]
        detection_sha256=digest(detection)
        witness_sha256=digest(witness)
        assert saved==review["receipt"] and decision==review["handoff"]
        for run in review["run_ids"]:
            core,ctx=read_context(run)
            assert core["run"]["run_id"]==ctx["run_id"]==run
        assert decision["decision"]["production_authorized"] is False
        reuse = None
        if case["status"] in ("ESCALATED", "ADVISORY_ONLY") and review.get("learned_context", {}).get("references"):
            from learned_decision_projection import capacity_reuse_receipt
            context = review["learned_context"]
            reference, = context["references"]
            memory = load(ledger.clock, reference["reference_id"])
            reuse = capacity_reuse_receipt(saved, decision, context, case["incident_type"], memory)
        if case["status"]=="ADVISORY_ONLY":
            from capacity_real_ai import assert_no_workflow
            assert case["worker_submissions"]==case["action_attempts"]==0 and case["workflow_readback"]==assert_no_workflow(rid)=="NOT_FOUND"
            assert catalog_for_run(ledger.clock,rid)["cases"]==[]
            proof=review["learned_context"]
            assert proof["context_sha256"]==saved["record"]["context_sha256"]
            for ref in proof["references"]:
                record=load(ledger.clock,ref["reference_id"])
                assert digest(record)==ref["sha256"] and record["source_run_id"]==ref["run_id"]
                assert ref["run_id"] not in review["run_ids"] and ref["observed_evidence"] is False
            for role,decisions in proof["model_reviews"].items():
                output=decision["decision"][role.lower()]
                assert output is not None
                assert {k for k,v in decisions.items() if v=="APPLICABLE_CHECK"}==set(output["reference_ids"])&{r["citation_id"] for r in proof["references"]}
            results.append({"incident_type":case["incident_type"],"run_id":rid,"review_id":ident,
                "status":"ADVISORY_ONLY","reuse_receipt":reuse,"learned":False,"learned_context":proof,"detection_sha256":detection_sha256,"detection_witness_sha256":witness_sha256})
            continue
        if case["status"]=="ESCALATED":
            assert case["worker_submissions"]==case["action_attempts"]==0 and "learn" not in case
            assert catalog_for_run(ledger.clock,rid)["cases"]==[]
            if case.get("scenario")=="REVERSE_OBSERVATION_ORDER":
                from capacity_real_ai import assert_no_workflow
                assert case["workflow_readback"]==assert_no_workflow(rid)=="NOT_FOUND"
                assert case["plan"]["plan"]["state"]=="ESCALATE" and case["fault_still_present"] is True
                refusal=case["policy_http"]
                assert refusal["http_status"]==409 and refusal["verified_context_sha256"]==digest(case["plan"])
                assert refusal["response"]=={"operational_decision":"DENY","production_authorized":False}
                assert refusal["admission_granted"] is False and refusal["action_receipts_unchanged"] is True
                for run in (case["review"]["support_run_id"],case["fresh_observation"]["run_id"]):
                    read_context(run)
                    assert catalog_for_run(ledger.clock,run)["cases"]==[]
            results.append({"incident_type":case["incident_type"],"run_id":rid,"review_id":ident,
                "status":"ESCALATED","reuse_receipt":reuse,"review_sha256":saved["receipt_sha256"],"learned":False,"detection_sha256":detection_sha256,"detection_witness_sha256":witness_sha256})
            continue
        assert case["status"]=="RECOVERED" and case["worker_submissions"]==case["action_attempts"]==1
        receipt_id=case["receipt_id"]
        assert re.fullmatch(r"ACT-[a-f0-9]{32}",receipt_id)
        receipt=json.loads((root/(receipt_id+".json")).read_text())
        assert receipt["receipt_id"]==receipt_id and digest(receipt)==case["receipt_sha256"]
        args={k:receipt[k] for k in FIELDS}
        policy=read_policy(receipt["admission_id"])
        validate_capacity_result(receipt,read_context(rid)[0]["run"],args,policy)
        actual,history=asyncio.run(collect(rid,args))
        assert actual==receipt and history==case["temporal"]
        verdict=verify(case)
        assert verdict==case["verification"] and verdict["status"]=="RECOVERED"
        learned=case["learn"]["record"];cid=case["comparison_run_id"]
        assert load(ledger.clock,learned["case_id"])==learned and digest(learned)==case["learn"]["case_sha256"]
        assert learned["policy_readback_sha256"]==digest(policy)
        assert learned["temporal_history_sha256"]==digest(history)
        assert learned["verification_sha256"]==digest(verdict)
        for run in (rid,cid):
            assert catalog_for_run(ledger.clock,run)["cases"]==[{"case":learned,"case_sha256":digest(learned)}]
        refresh=case["fresh_observation"]
        _,ctx=read_context(refresh["run_id"])
        assert ctx["evidence"]==[{"evidence_id":refresh["evidence_id"],"payload_hash":refresh["payload_hash"]}]
        assert catalog_for_run(ledger.clock,refresh["run_id"])["cases"]==[]
        if "dispatch_journal" in case:
            record=dispatch.read(rid)
            assert record==case["dispatch_journal"] and record["state"]=="RECOVERED"
            assert record["detection_sha256"]==detection_sha256 and record["witness_sha256"]==witness_sha256
            assert record["review_sha256"]==saved["receipt_sha256"] and record["decision_sha256"]==decision["decision_sha256"]
            assert record["receipt_sha256"]==digest(receipt) and record["history_sha256"]==digest(history)
            assert record["verification_sha256"]==digest(verdict) and record["learn_sha256"]==digest(learned)
            row={"run_id":rid,"journal_sha256":digest(record)}
            if "dispatch_reconciliation" in case:
                proof=case["dispatch_reconciliation"]
                assert proof["classification"]=="VERIFIED_EXISTING_RECOVERY_FINALIZATION"
                assert proof["prior_state"]=="SUBMITTING" and proof["final_state"]=="RECOVERED"
                assert proof["final_journal_sha256"]==digest(record)
                prior_record={**record,"state":"SUBMITTING",**{k:None for k in ("receipt_sha256","history_sha256","verification_sha256","learn_sha256")}}
                assert proof["prior_journal_sha256"]==digest(prior_record)
                assert proof["store_reopened"] is True and proof["idempotent_readback"] is True
                assert proof["new_workflow_submissions"]==proof["new_inference_calls"]==proof["new_learn_records"]==0
                assert proof["production_authorized"] is False
                row["reconciliation_sha256"]=digest(proof)
            if "dispatch_checkpoint" in case:
                proof=case["dispatch_checkpoint"]
                checkpoint=dispatch.read_checkpoint(rid)
                assert proof["classification"]=="VERIFIED_RECOVERY_CHECKPOINT_REOPEN"
                assert proof["checkpoint_sha256"]==digest(checkpoint)
                assert checkpoint["case"]==dispatch.recovery_case(case)
                assert proof["prior_journal_sha256"]==checkpoint["prior_journal_sha256"]==digest(prior_record)
                assert checkpoint["reference_content_sha256"]==digest({k:v for k,v in learned.items() if k not in ("case_id","learned_at")})
                assert proof["learn_absent_before_reopen"] is True and proof["store_reopened"] is True
                assert proof["idempotent_readback"] is True and proof["learn_records_created"]==1
                assert proof["new_workflow_submissions"]==proof["new_inference_calls"]==0 and proof["production_authorized"] is False
                row["checkpoint_sha256"]=digest(checkpoint)
            journal_rows.append(row)
        results.append({"incident_type":case["incident_type"],"run_id":rid,"review_id":ident,
            "status":"RECOVERED","review_sha256":saved["receipt_sha256"],"receipt_sha256":digest(receipt),"detection_sha256":detection_sha256,"detection_witness_sha256":witness_sha256,
            "policy_sha256":digest(policy),"history_sha256":digest(history),"verification_sha256":digest(verdict),
            "learned":True,"case_id":learned["case_id"],"case_sha256":digest(learned)})
    poll_receipts=[]
    if "poll_receipts" in report:
        from periodic_incident_detector import DurableCapacityDetector
        for case in report["cases"]+report["negative_cases"]+report["recurrences"]:
            receipt=DurableCapacityDetector(ledger.clock,case["incident_type"],case["detection"]["target_id"]).read()
            assert receipt["state"]=="DETECTED" and receipt["poll_count"]==5 and receipt["detection"]==case["detection"]
            poll_receipts.append({"run_id":case["original_run_id"],"receipt":receipt})
        assert len(poll_receipts)==9 and poll_receipts==report["poll_receipts"]
    overlap=None
    if report.get("dispatch_mode")=="SHARED_OWNER_CONCURRENT_REAL_AI_PLANS":
        from capacity_product_transport import measure_batch_overlap
        overlap=measure_batch_overlap(report["cases"],root)
        assert digest(overlap)==digest(report["temporal_overlap"])
        assert report["temporal_history_overlap_attested"] is (overlap["workflow"]["all_overlap_ns"]>0)
    if journal_rows:
        assert len(journal_rows)==report["recovered"]==3
        assert all(digest(dispatch.read(row["run_id"]))==row["journal_sha256"] for row in journal_rows)
    assert before==counts() and snapshot==ledger_snapshot(ledger)
    assert sum(x["learned"] for x in results)==report["recovered"]
    return {"classification":"V3_CAPACITY_POST_RESTART_READBACK","source_sha":report["source_sha"],
        "result":"PASS","cases":results,"recovered":report["recovered"],"learned":report["learned"],
        "negative_escalated":report["negative_escalated"],"reuse_contexts":report["reuse_contexts"],"reuse_model_reviews":report["reuse_model_reviews"],"canonical_ledger":True,"prior_reviews_preserved":len(prior),"ledger_counts":before,"inference_performed":False,"workflow_submissions":0,"production_authorized":False,
        **({"temporal_overlap":overlap} if overlap is not None else {}),
        **({"dispatch_journals":journal_rows} if journal_rows else {}),
        **({"poll_receipts":poll_receipts} if poll_receipts else {})}
