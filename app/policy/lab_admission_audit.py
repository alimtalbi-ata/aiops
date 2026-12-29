"""Read-only proof of the persisted autonomous LAB admission after service restart."""
import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from .lab_admission_journal import AdmissionJournal,TTL_SECONDS
from .lab_autonomy import digest

def verify_persisted_admission(db, report, *, expected_ids=None):
    return _verify_persisted_admission(db, report, "RECOVERED", expected_ids)


def _verify_persisted_admission(db, report, expected_status, expected_ids):
    verification=report["verification"]
    if expected_status=="NOT_RECOVERED" and verification["measurements"]["within_baseline_tolerance"] is not False:
        raise ValueError("negative episode requires a measurement outside tolerance")
    if (report["classification"]!="V3_E17_AUTONOMOUS_CAMPAIGN" or report["result"]!="PASS"
            or report["worker_submissions"]!=1 or report["hitl_receipts"]!=0
            or report["production_authorized"] is not False or report["operational_decision"]!="DENY"):
        raise ValueError("unqualified autonomous campaign")
    action=report["action_receipt"]
    plan=report["review"]["plan"]
    rows=db.execute("SELECT admission_id FROM lab_admissions").fetchall()
    expected={action["admission_id"]} if expected_ids is None else set(expected_ids)
    if action["admission_id"] not in expected or len(rows)!=len(expected) or {r[0] for r in rows}!=expected:
        raise ValueError("unexpected Policy admission cardinality")
    saved=AdmissionJournal._read(db,action["admission_id"])
    grant=saved["record"]
    b=grant["binding"]
    if (digest(action)!=report["action_receipt_sha256"]
            or action["classification"]!="SYNTHETIC_LAB_AUTONOMOUS_ACTION_RECEIPT"
            or action["status"]!="SIMULATED" or action["executed_on_host"] is not False
            or action["production_authorized"] is not False or action["operational_decision"]!="DENY"
            or saved["admission_sha256"]!=action["admission_sha256"]
            or b!=action["binding"] or saved["consumed_at"]!=action["consumed_at"]
            or b["run_id"]!=report["workflow_id"] or b["workflow_id"]!=report["workflow_id"]
            or b["review_id"]!=report["review"]["review_id"] or b["plan_sha256"]!=digest(plan)
            or b["plan_sha256"]!=report["review"]["plan_sha256"]
            or b["context_sha256"]!=plan["target_context_sha256"]
            or b["lab_action"]!=plan["lab_action"] or b["incident_id"]!=plan["incident_id"]
            or report["verification"]["original_run_id"]!=b["run_id"]
            or report["verification"]["action_receipt_sha256"]!=report["action_receipt_sha256"]
            or verification["status"]!=expected_status):
        raise ValueError("persisted admission differs from execution")
    age=(datetime.fromisoformat(saved["consumed_at"])-datetime.fromisoformat(grant["issued_at"])).total_seconds()
    if not 0<=age<=TTL_SECONDS:raise ValueError("expired admission consumed")
    return {"classification":"V3_LAB_POLICY_ADMISSION_READBACK","result":"PASS",
            "admission_id":grant["admission_id"],"admission_sha256":saved["admission_sha256"],
            "run_id":b["run_id"],"plan_sha256":b["plan_sha256"],"consumed_at":saved["consumed_at"],
            "action_receipt_sha256":report["action_receipt_sha256"],"admission_count":1,
            "production_authorized":False,"operational_decision":"DENY"}

def verify_pair(db,reports):
    """Two complete, distinct LAB episodes in the same Policy journal."""
    return _verify_episodes(db,reports,("RECOVERED","RECOVERED"),"V3_LAB_AUTONOMOUS_PAIR_READBACK")


def verify_triplet(db,reports):
    """Two recovered episodes and a measured negative in the same journal."""
    return _verify_episodes(db,reports,("RECOVERED","RECOVERED","NOT_RECOVERED"),
                            "V3_LAB_AUTONOMOUS_TRIPLET_READBACK")


def _verify_episodes(db,reports,expected_statuses,classification):
    count=len(expected_statuses)
    if type(reports) is not list or len(reports)!=count:raise ValueError(f"{count} episodes required")
    runs=[];evidence=[];admissions=[];targets=[];reviews=[];receipts=[];incidents=[]
    for r in reports:
        v=r["verification"];p=r["review"];action=r["action_receipt"]
        runs.extend([r["workflow_id"],v["comparison_run_id"],r["application_probe"]["run_id"]])
        evidence.extend(e["evidence_id"] for e in v["original_evidence"]+v["comparison_evidence"]+r["application_probe"]["evidence"])
        admissions.append(action["admission_id"]);targets.append(action["binding"]["lab_action"]["target_id"])
        reviews.append(p["review_id"]);receipts.append(action["receipt_id"]);incidents.append(action["binding"]["incident_id"])
        if r["application_probe"]["service_run_id"]!=r["workflow_id"]:raise ValueError("foreign probe")
    for identities in (runs,evidence,admissions,targets,reviews,receipts,incidents):
        if len(identities)!=len(set(identities)):raise ValueError("cross-episode identity reused")
    if len(runs)!=3*count or len(evidence)!=11*count:raise ValueError("incomplete episode identities")
    results=[_verify_persisted_admission(db,r,status,admissions)
             for r,status in zip(reports,expected_statuses,strict=True)]
    return {"classification":classification,"result":"PASS","episodes":results,
            "distinct_runs":len(runs),"distinct_evidence":len(evidence),"admission_count":count,
            "production_authorized":False,"operational_decision":"DENY"}

if __name__=="__main__":
    if sys.argv[1:] not in ([],["--verify-triplet"]):
        raise SystemExit("unsupported audit mode")
    with closing(sqlite3.connect("file:/var/lib/aiops-lab-policy/admissions.sqlite3?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        value=json.load(sys.stdin)
        if sys.argv[1:]:
            result=verify_triplet(db,value)
        else:
            result=verify_pair(db,value) if type(value) is list else verify_persisted_admission(db,value)
        print(json.dumps(result,sort_keys=True))
