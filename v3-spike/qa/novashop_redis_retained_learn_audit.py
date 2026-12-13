"""Read-only audit of one qualified native Redis Learn archive; no live recurrence."""
import argparse
from contextlib import closing
from datetime import datetime,timedelta
import hashlib
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from autonomous_resolution_memory import load,catalog_for_run
from learned_rag_references import references,NOVASHOP_REDIS
from novashop_redis_recovery import digest,require
from novashop_redis_review import validate_redis_review

SOURCE="aee11d62c347ba86efe731ee9847dc0bbaeeacf9"
CASE="LEARN-b117fc00e8737fb8df08d2a5451d575980e940a412655e74c90367f19c6b1ed4"
PINS={
    "ai-ledger/enterprise-e2/world.sqlite3":"3182cd9efc16b7e606689f5a7c52ae5c02eb53ada9f1db9075e6161b292f369c",
    "ai-ledger/novashop-owner.sqlite3":"5bb7db06bf9daae0d04e981a2007b67f5d2ae16bd9c9ea13cea44d5df9fcb658",
    "native-policy/admissions.sqlite3":"60b081726f123eebcd0a637fc09aed832701cf70ecf88b24afd422a37cde5a25",
    "redis-recovery-comparison.sqlite3":"09c6a505f065edea832d3aa9ca1dffc69bfcadde6cdb9cebd327a3624fa70d72",
    "native-readback.json":"70c9bcb94b7c2d670cbb1f9569ed48def3a6ee88963fb29a23d713ee04ad57f3",
    "recovery-readback.json":"dcc00acee68e8249a0294071026df11125b9723024a46a31da7393d9e7ff101a",
    "redis-learn.json":"1592d6d40f13aaeda1e671ddc57f5e5458702f57f11511f22f4e286c9e9d7f69",
    "redis-native.json":"8179ff2fb5b843647d15a7c47bae6f86f7354de675c004e3203abeab47076f21",
    "redis-recovery-comparison.json":"c313eb92548f947c980e749ba8ee1c21fe2f547fb2b057d4a64954dad79b8da3",
    "sha.txt":"005826c335231bf97db167ce9578cd13f2c63fc582de1986d8a05c2d5dc4c1a6"}

def audit(root):
    def pins():
        for name,sha in PINS.items():
            path=root/name
            require(path.is_file() and not path.is_symlink() and path.stat().st_size<=4*1024*1024
                    and hashlib.sha256(path.read_bytes()).hexdigest()==sha)
    pins()
    require((root/"sha.txt").read_text().strip()==SOURCE)
    def read(name):return json.loads((root/name).read_text())
    def connect(name):return sqlite3.connect((root/name).resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
    clock=SimpleNamespace(connect=lambda:connect("ai-ledger/enterprise-e2/world.sqlite3"))
    n=read("native-readback.json");p=read("redis-native.json");r=read("recovery-readback.json")
    c=read("redis-recovery-comparison.json");l=read("redis-learn.json");a=n["native_authority"]
    learned=load(clock,CASE);rid=n["run"]["run_id"];cid=c["comparison_run"]["run_id"]
    state=a["readback"];effect=a["owner_effect"];history=a["native_temporal_history"]
    aid=a["admission"]["admission_id"];ledger=n["model_review_ledger"]
    require(l["classification"]=="NOVASHOP_REDIS_PRIVATE_LEARN_READBACK"
            and l["case"]==learned and l["case_sha256"]==digest(learned)
            and learned["source_run_id"]==rid and learned["comparison_run_id"]==cid
            and learned["original_evidence"]==n["evidence"] and learned["comparison_evidence"]==[c["evidence"]]
            and learned["verification_sha256"]==c["verify_sha256"]
            and learned["recovery_sha256"]==r["recovery_sha256"]==digest({k:v for k,v in r.items() if k!="recovery_sha256"})
            and learned["action_receipt_sha256"]==effect["effect_sha256"]==digest(effect["record"])
            and learned["temporal_history_sha256"]==digest(history)
            and learned["policy_readback_sha256"]==digest(state)
            and learned["review_receipt_sha256"]==ledger["receipt_sha256"]==state["record"]["binding"]["review_receipt_sha256"]
            and p["operator_restoration_required"] is False and n["aiops_worker_executed"] is True
            and r["outcome"]==c["status"]==learned["outcome"]=="RECOVERED"
            and all(x["production_authorized"] is False for x in (n,p,r,c,l,learned))
            and l["learn_eligible"] is False)
    databases=[("ai-ledger/enterprise-e2/world.sqlite3","ai_novashop_redis_reviews"),
               ("ai-ledger/novashop-owner.sqlite3","novashop_owner_effects"),
               ("native-policy/admissions.sqlite3","lab_admissions"),
               ("redis-recovery-comparison.sqlite3","novashop_redis_verify_publication")]
    records=[]
    for name,table in databases:
        with closing(connect(name)) as db:
            require(db.execute("PRAGMA integrity_check").fetchall()==[("ok",)])
            rows=db.execute("SELECT payload,payload_hash FROM "+table).fetchall()
            require(len(rows)==1 and rows[0][0] is not None)
            raw,sha=rows[0];record=json.loads(raw);require(digest(record)==sha)
            records.append(record)
            if table=="lab_admissions":
                require(db.execute("SELECT consumed_at FROM lab_admissions WHERE admission_id=?",(aid,)).fetchall()==[(state["consumed_at"],)] and state["consumed_at"] is not None)
    review=records[0]
    require(digest(review)==ledger["receipt_sha256"] and review["assessment"]==ledger["assessment"]==n["model_review"]
            and validate_redis_review(review["preflight"],review["candidate"],review["assessment"])==review["assessment"]
            and review["assessment"]["state"]=="OBSERVATION_SUPPORTED"
            and len(review["assessment"]["invocations"])==2 and all(x["status"]=="VALIDATED" for x in review["assessment"]["invocations"])
            and records[1]==effect["record"] and records[2]==state["record"] and records[3]==c)
    with closing(clock.connect()) as db:
        rows=db.execute("SELECT payload,payload_hash FROM measured_resolution_memory").fetchall()
        require(len(rows)==1 and json.loads(rows[0][0])==learned and rows[0][1]==digest(learned))
    for ident in (rid,cid):
        require(catalog_for_run(clock,ident)["cases"]==[{"case":learned,"case_sha256":digest(learned)}])
    future=(datetime.fromisoformat(learned["learned_at"])+timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    past=(datetime.fromisoformat(learned["learned_at"])-timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    query=["RUN-0000000000000000"];require(query[0] not in (rid,cid))
    evidence=[{"occurred_at":future}];refs=references(clock,NOVASHOP_REDIS,query,evidence)
    require(len(refs)==1 and refs[0]["reference_id"]==CASE and refs[0]["sha256"]==digest(learned) and refs[0]["observed_evidence"] is False)
    for ident in (rid,cid):
        require(references(clock,NOVASHOP_REDIS,[ident],evidence)==[])
    require(references(clock,NOVASHOP_REDIS,query,[{"occurred_at":past}])==[])
    for resource in ("NODE-CI-ENT-NOVASHOP-S3","NODE-CI-ENT-NOVASHOP-POSTGRES"):
        require(references(clock,resource,query,evidence)==[])
    pins()
    return {"classification":"NOVASHOP_REDIS_RETAINED_LEARN_RAG_AUDIT","result":"PASS","source_sha":SOURCE,
            "archive_run_id":49103359849,"archive_artifact_id":16671902327,"source_run_id":rid,"comparison_run_id":cid,
            "evidence_id":c["evidence"]["evidence_id"],"learn_case_id":CASE,"learn_case_sha256":digest(learned),
            "sqlite_integrity":"PASS","databases_checked":4,"receipt_hashes_checked":5,"references":refs,
            "exclusion_checks":5,"lookup_context":"HYPOTHETICAL_FUTURE_NOT_A_CREATED_RUN",
            "actual_recurrence_observed":False,"live_service_readback":False,"new_model_calls":0,"new_runs":0,"new_actions":0,
            "production_authorized":False,"learn_eligible":False}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("archive",type=Path)
    print(json.dumps(audit(p.parse_args().archive),indent=2,sort_keys=True))
