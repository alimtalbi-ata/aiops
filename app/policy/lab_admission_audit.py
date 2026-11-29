"""Read-only proof of the persisted autonomous LAB admission after service restart."""
import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from .lab_admission_journal import AdmissionJournal,TTL_SECONDS
from .lab_autonomy import digest

def verify_persisted_admission(db, report):
    if (report["classification"]!="V3_E17_AUTONOMOUS_CAMPAIGN" or report["result"]!="PASS"
            or report["worker_submissions"]!=1 or report["hitl_receipts"]!=0
            or report["production_authorized"] is not False or report["operational_decision"]!="DENY"):
        raise ValueError("unqualified autonomous campaign")
    action=report["action_receipt"]
    plan=report["review"]["plan"]
    rows=db.execute("SELECT admission_id FROM lab_admissions").fetchall()
    if rows!=[(action["admission_id"],)]:raise ValueError("unexpected Policy admission cardinality")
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
            or report["verification"]["status"]!="RECOVERED"):
        raise ValueError("persisted admission differs from execution")
    age=(datetime.fromisoformat(saved["consumed_at"])-datetime.fromisoformat(grant["issued_at"])).total_seconds()
    if not 0<=age<=TTL_SECONDS:raise ValueError("expired admission consumed")
    return {"classification":"V3_LAB_POLICY_ADMISSION_READBACK","result":"PASS",
            "admission_id":grant["admission_id"],"admission_sha256":saved["admission_sha256"],
            "run_id":b["run_id"],"plan_sha256":b["plan_sha256"],"consumed_at":saved["consumed_at"],
            "action_receipt_sha256":report["action_receipt_sha256"],"admission_count":len(rows),
            "production_authorized":False,"operational_decision":"DENY"}

if __name__=="__main__":
    with closing(sqlite3.connect("file:/var/lib/aiops-lab-policy/admissions.sqlite3?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        print(json.dumps(verify_persisted_admission(db,json.load(sys.stdin)),sort_keys=True))
