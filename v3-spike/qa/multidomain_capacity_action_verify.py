"""Actual local fixture actions + real Core/Evidence post-action verification.

Plan and model hashes are explicitly contract fixtures. No Temporal submission,
real AI admission, tenant ACL, Learn, or production qualification is claimed.
"""
import json,os,re,sqlite3,sys,uuid
from pathlib import Path
from datetime import datetime,timezone
from copy import deepcopy
from contextlib import ExitStack,nullcontext
from enterprise_context import digest
from core_ingest import create_and_persist
from lab_context import dynamic_context
from evidence_retrieval import index_references
from lab_capacity_fixtures import CapacityFixture
from recovery_verify import verify_capacity_action
from policy.lab_admission_journal import CapacityAdmissionJournal
from policy.lab_autonomy import CAPACITY_SCOPES
from policy.test_capacity_admission import input_for,rehash
from multidomain_capacity_persistence import port

def main(mode,report_path,*,orchestrated=False,real_ai=False,dispatch_strategy="batch"):
    """Existing guarded CI entrypoint. No client entrypoint is exposed here."""
    if (os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted"
            or os.environ.get("V3_ROOT")!="/tmp/aiops-v3-ci"):
        raise ValueError("CI LAB scope required")
    if dispatch_strategy not in ("batch","ready") or (dispatch_strategy=="ready" and
            (mode!="publish" or orchestrated is not True or real_ai is not True)):
        raise ValueError("invalid CI dispatch strategy")
    transport=None
    extra={}
    if orchestrated:
        from capacity_temporal_ci import run_action,policy_readback,prove_policy_denial
        transport=(run_action,policy_readback,prove_policy_denial)
        if mode=="publish" and dispatch_strategy=="batch":
            from capacity_temporal_ci import run_actions
            extra["batch_action"]=run_actions
    return _campaign(mode,report_path,clock_root=Path(os.environ["V3_ROOT"]),
        source_sha=os.environ["GITHUB_SHA"],token=os.environ["V3_LAB_TOKEN"],
        orchestrated=orchestrated,real_ai=real_ai,transport=transport,**extra)

def _campaign(mode,report_path,*,clock_root,source_sha,token,orchestrated,real_ai,transport,batch_action=None):
    """Internal bounded campaign engine with explicit deployment inputs.

    This is not a launch authority. The deployment entrypoint must attest the
    isolated runtime, image, target and credentials before invoking this engine.
    The existing CI-only entrypoint above retains its original scope restriction.
    """
    if (mode not in ("publish","readback") or type(orchestrated) is not bool
            or type(real_ai) is not bool or not isinstance(clock_root,Path)
            or not clock_root.is_absolute() or clock_root.resolve()!=clock_root
            or not isinstance(source_sha,str) or not re.fullmatch(r"[a-f0-9]{40}",source_sha)
            or not isinstance(token,str) or not re.fullmatch(r"[a-f0-9]{64}",token)
            or (real_ai and not orchestrated)
            or (batch_action is not None and (not callable(batch_action) or not orchestrated or mode!="publish"))):
        raise ValueError("invalid bounded campaign binding")
    root=clock_root
    if orchestrated:
        if type(transport) is not tuple or len(transport)!=3 or not all(callable(fn) for fn in transport):
            raise ValueError("explicit bounded transport required")
        run_action,policy_readback,prove_policy_denial=transport
        root=root/("capacity-real-ai" if real_ai else "capacity-temporal")
        if not root.is_dir() or root.resolve()!=root:raise ValueError("invalid receipt directory")
    elif transport is not None:
        raise ValueError("unexpected local transport")
    cp,tp,ep=(18110,18111,18112) if orchestrated else (port("core",810),port("twin",811),port("evidence",812))
    def load(rid):
        from bounded_http_transport import get_json
        # The NOC projection intentionally omits scenario_id. Read the actual
        # internal Core run, then cross-check all projected identity fields.
        before=get_json(cp,token,"/api/runs/"+rid)["run"]
        core,ctx=dynamic_context(cp,token,rid,tp,ep,"NODE-CI-ROOT",include_signals=True,multiasset=True)
        after=get_json(cp,token,"/api/runs/"+rid)["run"]
        if (before!=after or before["run_id"]!=rid or before["scenario_id"]!="CI-INGEST"
            or before["mode"]!="DEMO" or before["status"]!="CREATED"
            or any(before[k]!=value for k,value in core["run"].items())):
            raise ValueError("Core canonical and NOC projections differ")
        return {**core,"run":before},ctx
    dbpath=root/"capacity-action-admissions.sqlite3"
    journal=lambda loader:CapacityAdmissionJournal(lambda:sqlite3.connect(dbpath),loader,lambda:True)
    def read_policy(admission_id):
        if orchestrated:return policy_readback(admission_id)
        saved=journal(lambda _:None).read(admission_id)
        r=saved["record"]
        if saved["consumed_at"] is None:raise ValueError("not consumed")
        return {"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":admission_id,
                "admission_sha256":saved["admission_sha256"],"binding":r["binding"],"consumed_at":saved["consumed_at"],
                "execution_status":"NOT_EXECUTED","production_authorized":False,"operational_decision":"DENY","executed_on_host":False}
    def observation(target,phase,receipt_hash=None):
        data={"p":phase,"t":target.target_id,"m":target.probe(),"at":datetime.now(timezone.utc).isoformat()}
        if receipt_hash is not None:data["a"]=receipt_hash
        return data
    def publish(kind,observations,*,detection_witness=False):
        resource=CAPACITY_SCOPES[kind][1]
        rows=[]
        for data in observations:
            message=json.dumps(data,sort_keys=True,separators=(",",":"))
            assert len(message)<=256
            prefix="cap-detect-" if detection_witness else "cap-live-"
            source=("lab-capacity-detection-witness" if detection_witness else
                    "lab-capacity-live-refresh" if data["p"]=="refresh" else "lab-capacity-live-probe")
            rows.append({"id":prefix+data["t"]+"-"+data["p"],"kind":"event","source":source,
                "resource":resource,"tenant":"synthetic-demo","synthetic":True,"severity":"critical" if data["p"]=="fault" else "warning",
                "enterprise":{"asset_id":resource,"occurred_at":datetime.fromisoformat(data["at"]).strftime("%Y-%m-%dT%H:%M:%SZ"),"message":message}})
        return create_and_persist(rows,cp,token,ep)
    def verify(case):
        def read_receipt(ident):
            saved=json.loads((root/(ident+".json")).read_text())
            if saved["receipt_id"]!=ident:raise ValueError("wrong local receipt")
            return saved
        workflow_reader=None
        if real_ai:
            import asyncio
            from capacity_product_transport import collect
            workflow_reader=lambda rid,args:asyncio.run(collect(rid,args))
        return verify_capacity_action(read_context=load,read_receipt=read_receipt,read_policy=read_policy,
                    original_run_id=case["original_run_id"],comparison_run_id=case["comparison_run_id"],
                    receipt_id=case["receipt_id"],receipt_sha256=case["receipt_sha256"],read_workflow=workflow_reader)
    if mode=="readback" and real_ai:
        from capacity_real_ai_readback import readback
        return readback(root,report_path,load,read_policy,verify,clock_root=clock_root,source_sha=source_sha)
    if mode=="readback":
        report=json.loads(Path(report_path).read_text())
        assert report["source_sha"]==source_sha
        for case in report["cases"]:assert verify(case)==case["verification"]
        return report
    assert mode=="publish"
    # Archive evidence is only used by the contract-fixture path. The real
    # model path builds its own support and fault evidence from live probes.
    archive=None
    if real_ai:
        if not orchestrated or report_path is not None:
            raise ValueError("real AI campaign must be independent of fixture archives")
    else:
        archive=json.loads(Path(report_path).read_text())
        assert archive["source_sha"]==source_sha
    cases=[];negative_cases=[];recurrences=[]
    if real_ai:
        from capacity_real_ai import review_live,make_proposal,prepare_runtime,observation_record
        # GAMMA already owns the canonical EnterpriseClock under V3_ROOT.
        # Action receipts stay in the separately mounted owner directory.
        ai=prepare_runtime(clock_root)
        assert not (root/"enterprise-e2").exists()
    dispatch=None
    if real_ai:
        from autonomous_dispatch import CapacityDispatch
        dispatch=CapacityDispatch(ai["runtime"].ledger.clock)
    scenarios=[(kind,False,False) for kind in CAPACITY_SCOPES]
    if real_ai:
        scenarios.extend((kind,True,False) for kind in CAPACITY_SCOPES)
        scenarios.extend((kind,False,True) for kind in CAPACITY_SCOPES)
    def refresh_for(kind,target,rid,fault):
        fresh=observation(target,"refresh")
        fresh["r"]=rid
        assert fresh["m"]==fault["m"] and fresh["at"]>fault["at"]
        published=publish(kind,[fresh])
        fr=published["core"]["run"]
        ev=published["stored_evidence"]
        assert len(ev)==1 and fr["run_id"]!=rid
        refresh={"classification":"SYNTHETIC_LAB_CAPACITY_REFRESH","target_id":target.target_id,
            "incident_type":kind,"resource":CAPACITY_SCOPES[kind][1],"original_run_id":rid,
            "run_id":fr["run_id"],"incident_id":fr["incident_id"],"measured_at":fresh["at"],
            "probe":fresh["m"],"evidence_id":ev[0]["evidence_id"],"payload_hash":ev[0]["payload_hash"],
            "production_authorized":False,"operational_decision":"DENY"}
        return refresh,ev
    def finalize(kind,target,rid,p,result,execution,refresh,a,review_result,detection,witness):
        sha=digest(result)
        after=observation(target,"after",sha)
        post=publish(kind,[after])
        if not orchestrated:
            with (root/(result["receipt_id"]+".json")).open("x") as f:json.dump(result,f,sort_keys=True)
        case={"incident_type":kind,"original_run_id":rid,"comparison_run_id":post["core"]["run"]["run_id"],
              "receipt_id":result["receipt_id"],"receipt_sha256":sha}
        verdict=verify(case)
        assert verdict["status"]=="RECOVERED" and verdict["fresh_post_action_observation"] is True
        assert verdict["worker_action_verified"] is real_ai and verdict["learn_eligible"] is real_ai
        assert verdict["causality_established"] is False
        if real_ai:assert verdict["worker_history_sha256"]==digest(execution) and verdict["worker_identity_attested"] is False
        assert target.attempts==1
        entry={**case,"verification":verdict,**({"temporal":execution,"fresh_observation":refresh,"plan_sha256":digest(p)} if orchestrated else {}),**({"status":"RECOVERED","review":review_result,"plan":a,"worker_submissions":1,"action_attempts":target.attempts} if real_ai else {})}
        if real_ai:
            from capacity_real_ai import remember_recovery
            entry["detection"]=detection
            entry["detection_witness"]=witness
            if dispatch is None:
                entry["learn"]=remember_recovery(ai,entry,root,load,read_policy)
            else:
                # The verified action is complete, but Learn is not yet written.
                from capacity_real_ai import recovery_readers,ledger_snapshot
                from autonomous_resolution_memory import catalog_for_run
                from autonomous_dispatch import CapacityDispatch
                from ai_invocation_ledger import InvocationLedger
                ledger=ai["runtime"].ledger
                snapshot=ledger_snapshot(ledger)
                assert catalog_for_run(ledger.clock,rid)["cases"]==[]
                checkpoint=dispatch.checkpoint_recovery(entry,**recovery_readers(ledger,root,load,read_policy))
                reopened=InvocationLedger(ai["clock_root"])
                pending=CapacityDispatch(reopened.clock)
                assert pending.read_checkpoint(rid)==checkpoint
                assert catalog_for_run(reopened.clock,rid)["cases"]==[]
                readers=recovery_readers(reopened,root,load,read_policy)
                repaired=pending.reconcile_checkpoint(rid,**readers)
                assert repaired["checkpoint_sha256"]==digest(checkpoint)
                assert pending.reconcile_checkpoint(rid,**readers)==repaired
                assert ledger_snapshot(reopened)==snapshot and target.attempts==1
                entry["learn"]=repaired["learn"]
                entry["dispatch_checkpoint"]={"classification":"VERIFIED_RECOVERY_CHECKPOINT_REOPEN",
                    "checkpoint_sha256":digest(checkpoint),"prior_journal_sha256":checkpoint["prior_journal_sha256"],
                    "learn_absent_before_reopen":True,"store_reopened":True,"learn_records_created":1,
                    "idempotent_readback":True,"new_workflow_submissions":0,"new_inference_calls":0,
                    "production_authorized":False}
                entry["dispatch_journal"]=repaired["journal"]
                assert pending.reconcile_recovered(entry,**readers)==repaired["journal"]
                entry["dispatch_reconciliation"]={"classification":"VERIFIED_EXISTING_RECOVERY_FINALIZATION",
                    "prior_state":"SUBMITTING","prior_journal_sha256":checkpoint["prior_journal_sha256"],
                    "final_state":"RECOVERED","final_journal_sha256":digest(repaired["journal"]),
                    "store_reopened":True,"idempotent_readback":True,"new_workflow_submissions":0,
                    "new_inference_calls":0,"new_learn_records":0,"production_authorized":False}
        cases.append(entry)
    pending=[];real_pending=[]
    def execute_real_batch():
        # All positive reviews complete before any fresh admission observation.
        # Fail closed if a positive target was lost or a proposal is refused.
        assert len(real_pending)==3 and not cases
        ready=[]
        for kind,target,rid,refs,fault,original,history,review_result,detection,witness in real_pending:
            assert target.state=="FAULT" and target.attempts==0 and target.probe()==fault["m"]
            refresh,ev=refresh_for(kind,target,rid,fault)
            review=review_result["review_id"]
            def loader(ident,review=review,history=history,original=original,refresh=refresh):
                if ident!=review:raise ValueError("review identity changed")
                return make_proposal(ai,review,history,load,original,refresh)
            a=loader(review);p=a["plan"]
            assert p["state"]=="PROPOSED" and p["max_attempts"]==1
            assert index_references(load(rid)[1]["evidence"])==index_references(refs)
            ready.append((kind,target,rid,a,p,refresh,ev,loader,review_result,detection,witness))
        items=[(t,a,lambda rid=rid:load(rid)[0]["run"],loader)
               for _,t,rid,a,_,_,_,loader,_,_,_ in ready]
        dispatch.submitting([a for _,a,_,_ in items])
        outcomes=batch_action(items,root)
        assert len(outcomes)==len(ready)
        for (kind,target,rid,a,p,refresh,ev,_,review_result,detection,witness),(result,execution) in zip(ready,outcomes):
            assert result["binding"]["plan_sha256"]==digest(p)
            assert index_references(load(refresh["run_id"])[1]["evidence"])==index_references(ev)
            finalize(kind,target,rid,p,result,execution,refresh,a,review_result,detection,witness)
        cases.sort(key=lambda c:list(CAPACITY_SCOPES).index(c["incident_type"]))
    if batch_action is not None:
        # Keep CPU last only within positives, never reorder Learn dependencies.
        scenarios.sort(key=lambda row:(row[2],row[1],row[0]=="CPU_SATURATION"))
    with ExitStack() as owners:
        for kind,negative,recurrence in scenarios:
            if real_ai and batch_action is not None and (negative or recurrence) and real_pending and not cases:
                execute_real_batch()
            fixture=CapacityFixture(kind,orchestrated=orchestrated,model_review=real_ai)
            with (nullcontext(owners.enter_context(fixture)) if batch_action is not None and not (negative or recurrence) else fixture) as target:
                prior_support=None
                refresh=review_result=witness=None
                if recurrence or negative:
                    import time
                    # Ensure a new second-precision observation strictly follows Learn.
                    time.sleep(1.05)
                if negative:
                    from capacity_real_ai import measured_support
                    import time
                    # Actual measurement before baseline/fault, not a rewritten timestamp.
                    prior_support=measured_support(kind,target,None,cp,token,ep)
                    time.sleep(1.05)
                detection=None
                if real_ai:
                    import time
                    from periodic_incident_detector import DurableCapacityDetector,validate_capacity_detection
                    detector=DurableCapacityDetector(ai["runtime"].ledger.clock,kind,target.target_id)
                    detector.register()
                    # Observe three nominal windows; only the latest two are admitted.
                    for _ in range(2):
                        detector.observe(observation(target,"baseline"))
                        time.sleep(1.05)
                    baseline=observation(target,"baseline")
                    detector.observe(baseline)
                    if detector.state!="ARMED":raise ValueError("nominal capacity not commissioned")
                    target.inject()
                    detector.observe(observation(target,"fault"))
                    time.sleep(1.05)
                    fault=observation(target,"fault")
                    detection=detector.observe(fault)
                    if detection is None or detector.polls!=5:raise ValueError("no consecutive measured capacity fault")
                    validate_capacity_detection(detection,baseline,fault)
                else:
                    baseline=observation(target,"baseline")
                    target.inject()
                    fault=observation(target,"fault")
                pre=publish(kind,[baseline,fault])
                run=pre["core"]["run"];rid=run["run_id"];iid=run["incident_id"]
                refs=sorted(index_references(pre["stored_evidence"]).values(),key=lambda x:x["evidence_id"])
                if real_ai:
                    # The first windows are independently persisted without changing
                    # the canonical two-Evidence AI/Policy action run.
                    from periodic_incident_detector import verify_capacity_detection_witness
                    observed=publish(kind,[detection["baseline_windows"][0],detection["fault_windows"][0]],detection_witness=True)
                    wr=observed["core"]["run"]
                    witness={"run_id":wr["run_id"],"incident_id":wr["incident_id"],
                             "evidence":sorted(index_references(observed["stored_evidence"]).values(),key=lambda x:x["evidence_id"])}
                    verify_capacity_detection_witness(detection,witness,load,rid,CAPACITY_SCOPES[kind][1])
                    original=observation_record(kind,target,rid,iid,fault)
                    if dispatch is not None and not (negative or recurrence):dispatch.claim(load,rid,detection,witness)
                    history,review_result=review_live(ai,kind,target,rid,fault,cp,token,ep,tp,load,prior_support=prior_support)
                    review=review_result["review_id"]
                    if dispatch is not None and not (negative or recurrence):dispatch.reviewed(rid,review_result,ai["runtime"].ledger)
                    if recurrence or negative:
                        prior_case=next(c for c in cases if c["incident_type"]==kind)
                        learned=review_result["learned_context"]
                        if prior_case["status"]=="RECOVERED":
                            assert len(learned["references"])==1
                            ref=learned["references"][0]
                            assert ref["reference_id"]==prior_case["learn"]["case_id"] and ref["sha256"]==prior_case["learn"]["case_sha256"]
                            assert ref["run_id"]==prior_case["original_run_id"] and ref["observed_evidence"] is False
                            assert ref["run_id"] not in review_result["run_ids"]
                            assert ref["citation_id"] not in {e["evidence_id"] for e in review_result["handoff"]["decision"]["observed_evidence"]}
                        else:assert learned["references"]==[]
                    if recurrence:
                        from capacity_real_ai import assert_no_workflow
                        from autonomous_resolution_memory import catalog_for_run
                        assert target.attempts==0 and target.probe()==fault["m"]
                        assert assert_no_workflow(rid)=="NOT_FOUND"
                        assert catalog_for_run(ai["runtime"].ledger.clock,rid)["cases"]==[]
                        recurrences.append({"incident_type":kind,"original_run_id":rid,"status":"ADVISORY_ONLY","detection":detection,"detection_witness":witness,
                            "review":review_result,"worker_submissions":0,"action_attempts":0,"workflow_readback":"NOT_FOUND"})
                        continue
                    # Expired process or a changed fault is an escalation, never an action.
                    if target.probe()!=fault["m"]:
                        if negative:raise ValueError("negative scenario fault expired before decision")
                        cases.append({"incident_type":kind,"original_run_id":rid,"status":"ESCALATED","detection":detection,"detection_witness":witness,
                            "reason":"FAULT_NO_LONGER_PRESENT","review":review_result,"worker_submissions":0,"action_attempts":target.attempts})
                        continue
                    if batch_action is not None and not negative:
                        real_pending.append((kind,target,rid,refs,fault,original,history,review_result,detection,witness))
                        continue
                    a=None;p=None
                else:
                    support=next(row for row in archive["incidents"] if row["incident_type"]!=kind)
                    sr,sc=load(support["run_id"])
                    # Real supporting evidence, but fixture proposal (not model output).
                    a=input_for(kind)
                    review="AI-"+uuid.uuid4().hex
                    a["review_id"]=review
                    a["observation"].update(target_id=target.target_id,run_id=rid,incident_id=iid,
                                            measured_at=fault["at"],probe=fault["m"])
                    p=a["plan"]
                    p.update(review_id=review,run_id=rid,incident_id=iid,target_context_sha256=digest([iid,rid,refs]),
                             observed_evidence=[{**e,"run_id":rid,"incident_id":iid} for e in refs]+
                                 [{**e,"run_id":sr["run"]["run_id"],"incident_id":sr["run"]["incident_id"]} for e in sc["evidence"]])
                    p["lab_action"]["target_id"]=target.target_id
                    rehash(a)
                execution=None
                if orchestrated:
                    # A fresh probe is acquired from the same owner, independently
                    # published in a third Run, and bound without changing old refs.
                    refresh,ev=refresh_for(kind,target,rid,fault)
                    loader=None
                    if real_ai:
                        loader=lambda _:make_proposal(ai,review,history,load,original,refresh)
                        a=loader(review);p=a["plan"]
                        if negative:
                            from capacity_real_ai import assert_no_workflow
                            from policy.lab_autonomy import evaluate_capacity_admission
                            from autonomous_resolution_memory import catalog_for_run
                            assert p["state"]=="ESCALATE" and p["lab_action"] is None and p["max_attempts"]==0
                            assert a["decision"]=="ESCALATE" and a["action_authorized"] is False
                            assert evaluate_capacity_admission(review,lambda _:a,enabled=True)["decision"]=="ESCALATE"
                            assert target.attempts==0 and target.probe()==fault["m"]
                            denied=prove_policy_denial(target,a,lambda:load(rid)[0]["run"],root,load_verified=loader)
                            missing=assert_no_workflow(rid)
                            for run_id in (rid,prior_support,refresh["run_id"]):
                                assert catalog_for_run(ai["runtime"].ledger.clock,run_id)["cases"]==[]
                            negative_cases.append({"incident_type":kind,"original_run_id":rid,"status":"ESCALATED","detection":detection,"detection_witness":witness,
                                "scenario":"REVERSE_OBSERVATION_ORDER","reason":p["reason"],"review":review_result,
                                "plan":a,"fresh_observation":refresh,"worker_submissions":0,"action_attempts":0,
                                "workflow_readback":missing,"fault_still_present":True,"policy_evaluator":"ESCALATE","policy_http":denied})
                            continue
                        if p["state"]!="PROPOSED":
                            cases.append({"incident_type":kind,"original_run_id":rid,"status":"ESCALATED","detection":detection,"detection_witness":witness,
                                "reason":p["reason"],"review":review_result,"plan":a,"fresh_observation":refresh,
                                "worker_submissions":0,"action_attempts":target.attempts})
                            continue
                    else:
                        a["fresh_observation"]=refresh;p["fresh_observation_sha256"]=digest(refresh);rehash(a)
                    assert index_references(load(rid)[1]["evidence"])==index_references(refs)
                    if batch_action is not None and not real_ai:
                        pending.append((kind,target,rid,a,p,refresh,ev))
                        continue
                    if real_ai:
                        # Non-batch path shares the exact pre-network journal
                        # barrier and final Verify/Learn checkpoint machinery.
                        dispatch.submitting_one(a)
                    result,execution=run_action(target,a,lambda:load(rid)[0]["run"],root,load_verified=loader)
                    assert result["binding"]["plan_sha256"]==digest(p)
                    assert index_references(load(refresh["run_id"])[1]["evidence"])==index_references(ev)
                else:
                    j=journal(lambda _:deepcopy(a))
                    grant=j.issue(review);args={**grant,"review_id":review,"plan_sha256":a["plan_sha256"]}
                    result=target.apply_consumed_admission(args=args,read_run=lambda:load(rid)[0]["run"],
                                consume_verified=j.consume,context_sha256=p["target_context_sha256"])
                finalize(kind,target,rid,p,result,execution,refresh,a,review_result,detection,witness)
        if batch_action is not None and not real_ai:
            assert len(pending)==3 and all(t.state=="FAULT" and t.attempts==0 and t.probe()==a["observation"]["probe"]
                                           for _,t,_,a,_,_,_ in pending)
            items=[(t,a,lambda rid=rid:load(rid)[0]["run"],lambda _,a=a:deepcopy(a))
                   for _,t,rid,a,_,_,_ in pending]
            outcomes=batch_action(items,root)
            assert len(outcomes)==len(pending)
            for (kind,target,rid,a,p,refresh,ev),(result,execution) in zip(pending,outcomes):
                assert result["binding"]["plan_sha256"]==digest(p)
                assert index_references(load(refresh["run_id"])[1]["evidence"])==index_references(ev)
                finalize(kind,target,rid,p,result,execution,refresh,a,None,None,None)
            cases.sort(key=lambda c:list(CAPACITY_SCOPES).index(c["incident_type"]))
    overlap=None
    if batch_action is not None:
        from capacity_product_transport import measure_batch_overlap
        overlap=measure_batch_overlap(cases,root)
    if real_ai:
        assert len(cases)==3 and {c["incident_type"] for c in cases}==set(CAPACITY_SCOPES)
        assert len(negative_cases)==3 and {c["incident_type"] for c in negative_cases}==set(CAPACITY_SCOPES)
        assert len(recurrences)==3 and {c["incident_type"] for c in recurrences}==set(CAPACITY_SCOPES)
        assert all(c["review"]["invocations"]>=1 and c["detection"]["observation_count"]==4 for c in cases+negative_cases+recurrences)
        from periodic_incident_detector import DurableCapacityDetector
        poll_receipts=[]
        for case in cases+negative_cases+recurrences:
            detection=case["detection"]
            receipt=DurableCapacityDetector(ai["runtime"].ledger.clock,case["incident_type"],detection["target_id"]).read()
            assert receipt["state"]=="DETECTED" and receipt["poll_count"]==5 and receipt["detection"]==detection
            poll_receipts.append({"run_id":case["original_run_id"],"receipt":receipt})
        from capacity_real_ai import ledger_snapshot
        after=ledger_snapshot(ai["runtime"].ledger)
        prior=ai["prior_reviews"]
        assert all(after.get(ident)==value for ident,value in prior.items())
        new={c["review"]["review_id"] for c in cases+negative_cases+recurrences}
        assert len(new)==9 and set(after)==set(prior)|new and not set(prior)&new
        return {"classification":"V3_CAPACITY_REAL_AI_CAMPAIGN","source_sha":source_sha,
                "result":"PASS_CONDITIONAL_CAMPAIGN","cases":cases,"model_attestations":ai["attestations"],
                "fixture_archive_used":False,"canonical_ledger":True,"prior_reviews":prior,"recurrences":recurrences,
                "poll_receipts":poll_receipts,
                "reuse_contexts":sum(bool(c["review"]["learned_context"]["references"]) for c in recurrences),
                "reuse_model_reviews":sum(len(v) for c in recurrences for v in c["review"]["learned_context"]["model_reviews"].values()),
                "negative_cases":negative_cases,"negative_escalated":len(negative_cases),
                "recovered":sum(c["status"]=="RECOVERED" for c in cases),"escalated":sum(c["status"]=="ESCALATED" for c in cases),
                "worker":"TEMPORAL","learn":"RECOVERED_ONLY","learned":sum("learn" in c for c in cases),"production_authorized":False,
                **({"dispatch_mode":"SHARED_OWNER_CONCURRENT_REAL_AI_PLANS","simultaneously_faulted_targets":len(real_pending),
                    "model_reviews_concurrent":False,"temporal_history_overlap_attested":overlap["workflow"]["all_overlap_ns"]>0,"temporal_overlap":overlap} if batch_action is not None else
                    {"dispatch_mode":"SEQUENTIAL_READY_REAL_AI_PLANS","model_reviews_concurrent":False,
                     "simultaneous_faults_attested":False,"temporal_history_overlap_attested":False})}
    ids={c[k] for c in cases for k in ("original_run_id","comparison_run_id")}
    assert len(ids)==6
    if orchestrated:
        ids.update(c["fresh_observation"]["run_id"] for c in cases)
        assert len(ids)==9
    return {"classification":"V3_CAPACITY_TEMPORAL_CONTRACT_FIXTURE" if orchestrated else "V3_CAPACITY_POLICY_LOCAL_ACTION_FRESH_EVIDENCE","source_sha":source_sha,
            "result":"PASS_TEMPORAL_FIXTURE_PLAN" if orchestrated else "PASS_LOCAL_ACTION_VERIFY_ONLY","cases":cases,"runs":9 if orchestrated else 6,"evidence":12 if orchestrated else 9,
            "policy":"PRODUCT_AUTHORITY" if orchestrated else "LOCAL_REAL_JOURNAL","advisory_plan":"CONTRACT_FIXTURE_NOT_MODEL",
            "worker":"TEMPORAL" if orchestrated else "NOT_RUN","learn":"NOT_RUN","production_authorized":False,
            **({"dispatch_mode":"SHARED_OWNER_CONCURRENT_SUBMISSIONS","simultaneously_faulted_targets":len(pending),
                "temporal_history_overlap_attested":overlap["workflow"]["all_overlap_ns"]>0,"temporal_overlap":overlap} if batch_action is not None else {})}

if __name__=="__main__":
    assert len(sys.argv)==3
    print(json.dumps(main(sys.argv[1],sys.argv[2]),sort_keys=True))
