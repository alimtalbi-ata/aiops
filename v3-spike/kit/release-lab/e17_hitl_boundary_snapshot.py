"""Read-only E17 decision boundary snapshots for an independent LAB witness.

Run inside the existing owner namespace against /audit/world.sqlite3.
This cannot create an approval, submit an action, or prove human presence.
Pair with native Temporal/Verify and an independent witnessed operator session.
"""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3

def require(ok,reason):
    if not ok: raise ValueError(reason)

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def snapshot(db_path,episode):
    rid=episode["run_id"]; iid=episode["incident_id"]; context=episode["context_sha256"]
    require(episode["classification"]=="V3_E17_NAMED_EPISODE_READY"
            and episode["production_authorized"] is False
            and re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
            and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",iid)
            and re.fullmatch(r"[a-f0-9]{64}",context),"invalid episode")
    require(db_path.is_file() and not db_path.is_symlink(),"private owner database required")
    with closing(sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro",uri=True,timeout=5)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        tables={x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        require({"hitl_decision_receipts","e17_submission_attempts"}<=tables,"missing native journal")
        decisions=[]
        for receipt_id,raw,h in db.execute("SELECT receipt_id,payload,payload_hash FROM hitl_decision_receipts"):
            record=json.loads(raw)
            require(digest(record)==h and record["receipt_id"]==receipt_id,"decision digest")
            if record["run_id"]!=rid: continue
            require(record["incident_id"]==iid and record["context_sha256"]==context
                    and record["evaluated_context_sha256"]==context
                    and record["lab_action"]==episode["lab_action"]
                    and record["decision_permission"]=="e17:decide"
                    and record["production_authorized"] is False
                    and record["operational_decision"]=="DENY","foreign decision")
            decisions.append({"receipt_id":receipt_id,"receipt_sha256":h,"decision":record["decision"],
                              "actor_sha256":digest(record["named_actor"]),"recorded_at":record["recorded_at"]})
        reservations=[]
        if "hitl_lab_reservations" in tables:
            for receipt_id,raw,h in db.execute("SELECT receipt_id,payload,payload_hash FROM hitl_lab_reservations WHERE run_id=?",(rid,)):
                record=json.loads(raw); b=record["binding"]
                require(digest(record)==h and b["run_id"]==b["workflow_id"]==rid and b["incident_id"]==iid
                        and b["receipt_id"]==receipt_id and b["context_sha256"]==context
                        and b["lab_action"]==episode["lab_action"] and record["production_authorized"] is False,
                        "foreign reservation")
                reservations.append({"receipt_id":receipt_id,"receipt_sha256":b["receipt_sha256"],"reservation_sha256":h})
        submissions=[{"receipt_id":i,"receipt_sha256":h,"state":s} for i,h,s in db.execute(
            "SELECT receipt_id,receipt_sha256,state FROM e17_submission_attempts WHERE run_id=?",(rid,))]
        db.rollback()
    return {"classification":"V3_E17_HITL_READONLY_SNAPSHOT","run_id":rid,"incident_id":iid,
            "context_sha256":context,"decisions":sorted(decisions,key=lambda x:x["receipt_id"]),
            "reservations":reservations,"submissions":submissions,"production_authorized":False,
            "human_presence_attested":False}

def compare(before,after,action):
    for k in ("classification","run_id","incident_id","context_sha256"):
        require(before[k]==after[k],"different episode")
    require(before["classification"]=="V3_E17_HITL_READONLY_SNAPSHOT"
            and before["production_authorized"] is after["production_authorized"] is False
            and before["human_presence_attested"] is after["human_presence_attested"] is False,"scope")
    require(not before["decisions"] and not before["reservations"] and not before["submissions"],"nonempty before state")
    require(len(after["decisions"])==len(after["reservations"])==len(after["submissions"])==1,"one explicit decision and submission required")
    d,=after["decisions"]; r,=after["reservations"]; s,=after["submissions"]; b=action["binding"]
    require(d["decision"]=="SIMULATE_ONLY" and s["state"]=="SUBMITTED"
            and all(d[k]==r[k]==s[k]==b[k] for k in ("receipt_id","receipt_sha256"))
            and b["run_id"]==b["workflow_id"]==before["run_id"]
            and b["incident_id"]==before["incident_id"] and b["context_sha256"]==before["context_sha256"]
            and action["production_authorized"] is False,"decision/action binding")
    return {"classification":"V3_E17_HITL_BOUNDARY_CROSSCHECK_ONLY","result":"PASS",
            "run_id":before["run_id"],"before_sha256":digest(before),"after_sha256":digest(after),
            "receipt_id":d["receipt_id"],"before_submissions":0,"after_submissions":1,
            "human_presence_attested":False,"production_authorized":False}

if __name__=="__main__":
    root=Path("/audit")
    print(json.dumps(snapshot(root/"world.sqlite3",json.loads((root/"named-episode.json").read_text())),sort_keys=True))
