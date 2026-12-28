"""Structured, verified LAB outcome memory, separate from observed Evidence.

Callers must be trusted readback adapters. This is not a diagnosis, training
operation, permission or a generic knowledge ingestion endpoint.
"""
import json
import re
from contextlib import closing
from datetime import datetime,timezone
from enterprise_context import digest
from evidence_retrieval import index_references

def remember(clock, report, *, worker, verification, policy, review):
    """Only store a measured outcome after independently reloading its sources."""
    action=report["action_receipt"]
    plan=report["review"]["plan"]
    run=report["workflow_id"]
    ah=digest(action)
    ph=digest(plan)
    if (report["classification"]!="V3_E17_AUTONOMOUS_CAMPAIGN" or report["result"]!="PASS"
            or report["hitl_receipts"]!=0 or report["worker_submissions"]!=1
            or report["production_authorized"] is not False or report["operational_decision"]!="DENY"
            or worker!=action or ah!=report["action_receipt_sha256"]
            or action["classification"]!="SYNTHETIC_LAB_AUTONOMOUS_ACTION_RECEIPT"
            or action["status"]!="SIMULATED" or action["executed_on_host"] is not False
            or action["production_authorized"] is not False or action["operational_decision"]!="DENY"
            or action["binding"]["run_id"]!=run or action["binding"]["workflow_id"]!=run
            or action["binding"]["plan_sha256"]!=ph or plan["run_id"]!=run
            or plan["state"]!="PROPOSED" or plan["production_authorized"] is not False
            or review!=report["review_readback"] or review["review_id"]!=plan["review_id"]
            or review["plan_sha256"]!=ph or review["production_authorized"] is not False
            or policy["classification"]!="V3_LAB_POLICY_ADMISSION_READBACK" or policy["result"]!="PASS"
            or policy["admission_id"]!=action["admission_id"]
            or policy["admission_sha256"]!=action["admission_sha256"]
            or policy["consumed_at"]!=action["consumed_at"] or policy["run_id"]!=run
            or policy["plan_sha256"]!=ph or policy["action_receipt_sha256"]!=ah
            or policy["admission_count"]!=1 or policy["production_authorized"] is not False
            or policy["operational_decision"]!="DENY"
            or verification!=report["verification"] or verification["classification"]!="SYNTHETIC_LAB_VERIFY"
            or verification["original_run_id"]!=run or verification["comparison_run_id"]==run
            or verification["action_receipt_id"]!=action["receipt_id"]
            or verification["action_receipt_sha256"]!=ah
            or verification["status"]!="RECOVERED" or verification["causality_established"] is not False
            or verification["production_authorized"] is not False or verification["operational_decision"]!="DENY"
            or verification["measurements"]["within_baseline_tolerance"] is not True):
        raise ValueError("unverified measured outcome")
    old=index_references(verification["original_evidence"])
    new=index_references(verification["comparison_evidence"])
    if not old or not new or set(old)&set(new):raise ValueError("ambiguous learned evidence")
    content={"classification":"SYNTHETIC_MEASURED_RESOLUTION_REFERENCE",
        "source_run_id":run,"comparison_run_id":verification["comparison_run_id"],
        "incident_id":action["binding"]["incident_id"],"review_id":plan["review_id"],
        "plan_sha256":ph,"action_receipt_sha256":ah,"policy_readback_sha256":digest(policy),
        "verification_sha256":digest(verification),"outcome":"RECOVERED",
        "scope":action["binding"]["lab_action"]["resource"],
        "action":"RESET_LAB_HTTP_DELAY","measurements":verification["measurements"],
        "original_evidence":[old[k] for k in sorted(old)],"comparison_evidence":[new[k] for k in sorted(new)],
        "root_cause":"UNKNOWN","causality_established":False,"observed_evidence":False,
        "production_authorized":False,"action_authorized":False,"operational_decision":"DENY"}
    return _remember_reference(clock,content)


def _remember_reference(clock,content):
    run=content["source_run_id"]
    ident="LEARN-"+digest(content)
    with closing(clock.connect()) as db,db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS measured_resolution_memory (case_id TEXT PRIMARY KEY, source_run_id TEXT UNIQUE NOT NULL, payload TEXT NOT NULL, payload_hash TEXT NOT NULL)")
        saved=db.execute("SELECT case_id,payload,payload_hash FROM measured_resolution_memory WHERE source_run_id=?",(run,)).fetchone()
        if saved:
            expected=json.loads(saved[1])
            if saved[0]!=ident or digest(expected)!=saved[2] or {k:v for k,v in expected.items() if k not in ("case_id","learned_at")}!=content:
                raise ValueError("conflicting learned outcome")
            return expected
        if db.execute("SELECT COUNT(*) FROM measured_resolution_memory").fetchone()[0]>=10000:
            raise ValueError("learned memory capacity exhausted")
        record={**content,"case_id":ident,"learned_at":datetime.now(timezone.utc).isoformat()}
        db.execute("INSERT INTO measured_resolution_memory VALUES(?,?,?,?)",(ident,run,json.dumps(record,sort_keys=True),digest(record)))
    return record

def load(clock,case_id):
    with closing(clock.connect()) as db:
        row=db.execute("SELECT source_run_id,payload,payload_hash FROM measured_resolution_memory WHERE case_id=?",(case_id,)).fetchone()
    if row is None:raise KeyError("missing learned case")
    return _decode_case(case_id, *row)


def _decode_case(case_id, source_run_id, raw, checksum):
    record=json.loads(raw)
    content={k:v for k,v in record.items() if k not in ("case_id","learned_at")}
    if digest(record)!=checksum or record["case_id"]!=case_id or record["source_run_id"]!=source_run_id or case_id!="LEARN-"+digest(content):
        raise ValueError("corrupt learned case")
    return record


def catalog_for_run(clock, run_id):
    """Bounded reference read for a verified Run; never initializes storage.

    The caller must independently verify Core ownership. Only cases attached
    to this exact Run are visible; no cross-world or tenant ACL claim.
    """
    with closing(clock.connect()) as db:
        db.execute("BEGIN")
        return _catalog_for_run(db, run_id)


def _catalog_for_run(db, run_id):
    from autonomous_dispatch import check_learn_binding, read_dispatch, read_verification
    if not isinstance(run_id,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",run_id):
        raise ValueError("invalid learned case query")
    exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='measured_resolution_memory'").fetchone()
    rows=[] if not exists else db.execute(
        "SELECT case_id,source_run_id,payload,payload_hash FROM measured_resolution_memory WHERE source_run_id=? OR json_extract(payload,'$.comparison_run_id')=? ORDER BY case_id LIMIT 21",
        (run_id,run_id)).fetchall()
    if len(rows)>20:raise ValueError("learned case catalogue truncated")
    result=[]
    for ident,source_run_id,raw,sha in rows:
        case=_decode_case(ident,source_run_id,raw,sha)
        if (run_id not in (case["source_run_id"],case["comparison_run_id"])
                or case["classification"]!="SYNTHETIC_MEASURED_RESOLUTION_REFERENCE"
                or case["outcome"]!="RECOVERED" or case["observed_evidence"] is not False
                or case["action_authorized"] is not False or case["production_authorized"] is not False
                or case["causality_established"] is not False or case["operational_decision"]!="DENY"):
            raise ValueError("invalid measured case reference")
        record = read_dispatch(db, source_run_id)
        verification = read_verification(db, source_run_id, record, allow_missing=True)
        if verification is not None:
            check_learn_binding(record, case, verification)
        result.append({"case":case,"case_sha256":sha})
    return {"classification":"SYNTHETIC_MEASURED_RESOLUTION_CATALOG",
            "run_id":run_id,"state":"REFERENCES_ONLY" if result else "NO_LOCAL_REFERENCE",
            "cases":result,"limit":20,"observed_evidence":False,
            "production_authorized":False,"operational_decision":"DENY"}


def validate_capacity_reference(case,*,read_receipt,read_policy,read_context,read_review,read_decision,read_workflow):
    """Validate independently re-read completed, recovered model-led LAB actions.

    This is structured reference memory, not training, causal proof or action
    authority. Readers are deployment-owned; no public mutation endpoint.
    A contract fixture or escalation must never be treated as learned success.
    """
    from copy import deepcopy
    from model_attestation import SPECS
    from ai_invocation_ledger import validate_record
    from recovery_verify import verify_capacity_action
    from worker.v3_autonomous_contract import CAPACITY_WORKFLOW,CAPACITY_ACTIVITY,FIELDS
    if (case["status"]!="RECOVERED" or type(case["worker_submissions"]) is not int or case["worker_submissions"]!=1
        or type(case["action_attempts"]) is not int or case["action_attempts"]!=1):
        raise ValueError("no recovered autonomous action")
    a=deepcopy(case["plan"]);p=a["plan"];rid=case["original_run_id"];cid=case["comparison_run_id"]
    review=p["review_id"];ph=digest(p)
    receipt=deepcopy(read_receipt(case["receipt_id"]));ah=digest(receipt)
    saved=deepcopy(read_review(review));handoff=deepcopy(read_decision(review))
    r=saved["record"];d=handoff["decision"]
    validate_record(r)
    if (p["classification"]!="SYNTHETIC_LAB_CAPACITY_RESOLUTION_PROPOSAL"
        or p["state"]!="PROPOSED" or p["run_id"]!=rid or p["max_attempts"]!=1
        or p["action_authorized"] is not False or p["production_authorized"] is not False
        or p["operational_decision"]!="DENY" or a["plan_sha256"]!=ph or case["plan_sha256"]!=ph
        or a["decision"]!="POLICY_REVIEW_REQUIRED" or r["review_id"]!=review
        or r["state"]!="CANDIDATE_ONLY" or d["state"]!="CANDIDATE_ONLY"
        or saved["receipt_sha256"]!=digest(r) or handoff["decision_sha256"]!=digest(d)
        or p["review_receipt_sha256"]!=saved["receipt_sha256"] or p["decision_sha256"]!=handoff["decision_sha256"]
        or d["review_id"]!=review or d["receipt_sha256"]!=saved["receipt_sha256"]
        or d["run_ids"]!=r["run_ids"] or d["context_sha256"]!=r["context_sha256"]
        or d["production_authorized"] is not False or d["action_authorized"] is not False
        or d["operational_decision"]!="DENY" or d["observed_evidence"]!=p["observed_evidence"]
        or d["analyst"]["verdict"]!="SELECT_CANDIDATE" or d["critic"]["verdict"]!="AGREE_CANDIDATE"
        or d["analyst"]["candidate_id"]!=p["candidate_id"] or d["critic"]["candidate_id"]!=p["candidate_id"]
        or [x["model"] for x in r["invocations"]]!=[s[0] for s in SPECS]
        or any(x["status"]!="VALIDATED" or x["retry_count"]!=0 for x in r["invocations"])
        or receipt["binding"]["plan_sha256"]!=ph or receipt["binding"]["review_id"]!=review
        or receipt["binding"]["run_id"]!=rid or receipt["binding"]["incident_type"]!=p["incident_type"]
        or receipt["binding"]["lab_action"]!=p["lab_action"] or ah!=case["receipt_sha256"]):
        raise ValueError("unbound model-led recovery")
    policy=deepcopy(read_policy(receipt["admission_id"]))
    actual,history=read_workflow(rid,{k:receipt[k] for k in FIELDS})
    if (actual!=receipt or history!=case["temporal"] or history["workflow_id"]!=rid
        or history["workflow_type"]!=CAPACITY_WORKFLOW or history["activity_type"]!=CAPACITY_ACTIVITY
        or history["attempt"]!=1 or history["receipt_sha256"]!=ah):
        raise ValueError("unverified Temporal execution")
    verified=verify_capacity_action(read_context=read_context,read_receipt=read_receipt,read_policy=read_policy,
        original_run_id=rid,comparison_run_id=cid,receipt_id=receipt["receipt_id"],receipt_sha256=ah,read_workflow=read_workflow)
    if (verified!=case["verification"] or verified["status"]!="RECOVERED"
        or verified["fresh_post_action_observation"] is not True or verified["policy_readback_sha256"]!=digest(policy)
        or verified["worker_action_verified"] is not True or verified["learn_eligible"] is not True
        or verified["worker_history_sha256"]!=digest(history) or verified["worker_identity_attested"] is not False):
        raise ValueError("unverified post-action measurement")
    fresh=a["fresh_observation"]
    if digest(fresh)!=p["fresh_observation_sha256"] or fresh!=case["fresh_observation"]:
        raise ValueError("unbound fresh observation")
    fc,fx=read_context(fresh["run_id"])
    if (fc["run"]["run_id"]!=fresh["run_id"] or fc["run"]["incident_id"]!=fresh["incident_id"]
        or fc["run"]["mode"]!="DEMO" or fc["run"]["status"]!="CREATED" or fc["production_authorized"] is not False
        or fx["run_id"]!=fresh["run_id"] or fx["production_authorized"] is not False or fx["policy"]!="DENY"
        or fx["root"]!=p["lab_action"]["resource"]
        or fx["evidence"]!=[{"evidence_id":fresh["evidence_id"],"payload_hash":fresh["payload_hash"]}]
        or len(fx["verified_signals"])!=1):raise ValueError("fresh evidence missing")
    sig=fx["verified_signals"][0]["signal"]
    if (index_references(fx["verified_signals"])!=index_references(fx["evidence"])
        or sig["source"]!="event:lab-capacity-live-refresh" or sig["enterprise"]["asset_id"]!=fresh["resource"]
        or sig["enterprise"]["occurred_at"]!=datetime.fromisoformat(fresh["measured_at"]).strftime("%Y-%m-%dT%H:%M:%SZ")
        or json.loads(sig["enterprise"]["message"])!={
        "p":"refresh","t":fresh["target_id"],"m":fresh["probe"],"at":fresh["measured_at"],"r":rid}
        or not datetime.fromisoformat(r["recorded_at"])<=datetime.fromisoformat(fresh["measured_at"])<datetime.fromisoformat(receipt["consumed_at"])):
        raise ValueError("fresh observation not after review and before action")
    # Keep shared catalogue schema and exact Run semantics; explicitly
    # distinguish capacity outcomes from the existing E17 reference.
    content={"classification":"SYNTHETIC_MEASURED_RESOLUTION_REFERENCE",
        "source_run_id":rid,"comparison_run_id":cid,"incident_id":p["incident_id"],"review_id":review,
        "incident_type":p["incident_type"],"measurement_classification":a["observation"]["measurement_classification"],
        "plan_sha256":ph,"action_receipt_sha256":ah,"policy_readback_sha256":digest(policy),
        "verification_sha256":digest(verified),"temporal_history_sha256":digest(history),
        "decision_sha256":handoff["decision_sha256"],"review_receipt_sha256":saved["receipt_sha256"],
        "refresh_run_id":fresh["run_id"],"refresh_evidence":{"evidence_id":fresh["evidence_id"],"payload_hash":fresh["payload_hash"]},
        "outcome":"RECOVERED","scope":p["lab_action"]["resource"],"action":p["lab_action"]["action"],
        "measurements":verified["measurements"],"original_evidence":verified["original_evidence"],
        "comparison_evidence":verified["comparison_evidence"],"root_cause":"UNKNOWN",
        "causality_established":False,"observed_evidence":False,"production_authorized":False,
        "action_authorized":False,"operational_decision":"DENY"}
    if (deepcopy(read_receipt(receipt["receipt_id"]))!=receipt or deepcopy(read_policy(receipt["admission_id"]))!=policy
        or deepcopy(read_review(review))!=saved or deepcopy(read_decision(review))!=handoff):
        raise ValueError("Learn inputs changed")
    return content


def remember_capacity(clock,case,*,read_receipt,read_policy,read_context,read_review,read_decision,read_workflow):
    content=validate_capacity_reference(case,read_receipt=read_receipt,read_policy=read_policy,
        read_context=read_context,read_review=read_review,read_decision=read_decision,read_workflow=read_workflow)
    return _remember_reference(clock,content)


def verify_existing_capacity_reference(clock,case,**readers):
    """No insert or repair: the canonical Learn row must already exist."""
    content=validate_capacity_reference(case,**readers)
    ident="LEARN-"+digest(content)
    saved=load(clock,ident)
    if {k:v for k,v in saved.items() if k not in ("case_id","learned_at")}!=content:
        raise ValueError("existing Learn reference differs from verified recovery")
    if case["learn"]["record"]!=saved or case["learn"]["case_sha256"]!=digest(saved):
        raise ValueError("recovery Learn receipt differs")
    if catalog_for_run(clock,case["original_run_id"])["cases"]!=[{"case":saved,"case_sha256":digest(saved)}]:
        raise ValueError("unexpected source Learn inventory")
    return saved

