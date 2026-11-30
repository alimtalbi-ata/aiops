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
    record=json.loads(row[1])
    content={k:v for k,v in record.items() if k not in ("case_id","learned_at")}
    if digest(record)!=row[2] or record["case_id"]!=case_id or record["source_run_id"]!=row[0] or case_id!="LEARN-"+digest(content):
        raise ValueError("corrupt learned case")
    return record


def catalog_for_run(clock, run_id):
    """Bounded reference read for a verified Run; never initializes storage.

    The caller must independently verify Core ownership. Only cases attached
    to this exact Run are visible; no cross-world or tenant ACL claim.
    """
    if not isinstance(run_id,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",run_id):
        raise ValueError("invalid learned case query")
    with closing(clock.connect()) as db:
        exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='measured_resolution_memory'").fetchone()
        rows=[] if not exists else db.execute(
            "SELECT case_id,payload,payload_hash FROM measured_resolution_memory WHERE source_run_id=? OR json_extract(payload,'$.comparison_run_id')=? ORDER BY case_id LIMIT 21",
            (run_id,run_id)).fetchall()
    if len(rows)>20:raise ValueError("learned case catalogue truncated")
    result=[]
    for ident,raw,sha in rows:
        case=load(clock,ident)
        if (digest(case)!=sha or case!=json.loads(raw) or run_id not in (case["source_run_id"],case["comparison_run_id"])
                or case["classification"]!="SYNTHETIC_MEASURED_RESOLUTION_REFERENCE"
                or case["outcome"]!="RECOVERED" or case["observed_evidence"] is not False
                or case["action_authorized"] is not False or case["production_authorized"] is not False
                or case["causality_established"] is not False or case["operational_decision"]!="DENY"):
            raise ValueError("invalid measured case reference")
        result.append({"case":case,"case_sha256":sha})
    return {"classification":"SYNTHETIC_MEASURED_RESOLUTION_CATALOG",
            "run_id":run_id,"state":"REFERENCES_ONLY" if result else "NO_LOCAL_REFERENCE",
            "cases":result,"limit":20,"observed_evidence":False,
            "production_authorized":False,"operational_decision":"DENY"}
