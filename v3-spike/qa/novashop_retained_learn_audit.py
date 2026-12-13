"""Read-only replay of the exact retained E34 real-model Learn archive.
No fresh fault, inference, action, or live readback is claimed.
"""
import argparse
from contextlib import closing
from datetime import datetime,timedelta,timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from autonomous_resolution_memory import load,catalog_for_run
from learned_rag_references import references,NOVASHOP
from novashop_s3_learn import validate_model_gate
from policy.lab_autonomy import digest
from worker.v3_novashop_transport import validate_state

SOURCE="aef5f87c6edc16c93f196b2f539a163b8a67fc70"
ARCHIVE_RUN=49039929327
PINS={"e34.json":"02bf50e776ccb0d793a1577f7662ff12ef472a3967b6d74981949a8f3c7cca33",
      "e34.sqlite3":"ef7259df6f687d1365e67d5345220c0ba53b4c07d62444a2bb93e034b0418147",
      "sha.txt":"df0b24a2ce07ab366e78b53077b678253969c675b964242d94a3454af1806af2"}
CASE="LEARN-114d2821ef3525645b2b308b7699859376dc3fe051b0a0ed100ea923d18f5a73"

def require(ok):
    if not ok:raise ValueError("unverified retained NovaShop Learn archive")

OCI_SOURCE="c766c7caae857a16f25d92a8f6bfc8a06fa1199b"
OCI_RUN=49043911283
OCI_ARTIFACT=16646367448
OCI_PINS={"e34.json":"a6652bd5016c37441bf5e7d1e1be0017e0060d8c3331593d63f8c4a047a1e8b2",
          "e34.sqlite3":"112b1506162b0549bab84482969b67d905c26c514305801d0e5aa869a5e90037",
          "sha.txt":"3c50677ef1ea1b466f9e610a42f7894891a1ef02ccc7eaa7b2362e04b2d6806a"}
OCI_CASE="LEARN-f44d7b9d9d416b07f92f5c1f50a7100681581d937f85302e164a271409aa91d0"
OCI_IMAGE="127.0.0.1:15080/aiops-v3/nova-s3@sha256:3f7c8d37dbd057e71e5b97d80270b5fe02a4ca7e523cedce46d8465fc5e63105"

def audit(root,*,oci=False):
    require(type(oci) is bool)
    pins=PINS if not oci else OCI_PINS
    source=SOURCE if not oci else OCI_SOURCE
    case_id=CASE if not oci else OCI_CASE
    archive_run=ARCHIVE_RUN if not oci else OCI_RUN
    archive_artifact=16643664486 if not oci else OCI_ARTIFACT
    for name,sha in pins.items():
        raw=(root/name).read_bytes()
        require(len(raw)<=1048576 and hashlib.sha256(raw).hexdigest()==sha)
    r=json.loads((root/"e34.json").read_bytes())
    require((root/"sha.txt").read_text().strip()==r["source_sha"]==source
            and r["private_learn_result"]=="PASS" and r["private_verify_attested"] is True
            and r["aiops_worker_executed"] is True and r["policy_admission_consumed"] is True
            and r["operator_cleanup_performed"] is False and r["production_authorized"] is False)
    def connect():
        return sqlite3.connect((root/"e34.sqlite3").resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
    clock=SimpleNamespace(connect=connect)
    learned=load(clock,case_id)
    action=r["worker_effect"];v=r["private_verify"];c=r["verify_comparison"];review=r["review"]["review"]
    state=r["admission_after"];run=r["review"]["run"];rid=run["run_id"];cid=c["comparison_run"]["run_id"]
    aid=action["admission_id"]
    validate_model_gate(r,review,r["models"])
    require(validate_state(state,run,{k:action[k] for k in ("admission_id","admission_sha256","review_id","plan_sha256")},consumed=True,expected_oci_image=OCI_IMAGE if oci else None)==action["binding"])
    require(learned==r["private_learn"]["case"] and digest(learned)==r["private_learn"]["case_sha256"]
            and learned["source_run_id"]==rid and learned["comparison_run_id"]==cid
            and learned["review_receipt_sha256"]==review["receipt_sha256"]==action["binding"]["review_receipt_sha256"]
            and learned["action_receipt_sha256"]==digest(action)==v["action_receipt_sha256"]==r["worker_effect_sha256"]
            and learned["verification_sha256"]==digest(v)==c["verify_sha256"]==r["private_verify_sha256"]
            and learned["policy_readback_sha256"]==digest(state)
            and learned["temporal_history_sha256"]==r["temporal_history"]["history_sha256"]==v["history_sha256"]
            and learned["measurements"]==v["measurements"]
            and v["status"]==c["status"]==learned["outcome"]=="RECOVERED"
            and len(v["checks"])==5 and all(x is True for x in v["checks"].values()))
    expected={"novashop_live_review":review,"lab_admissions":state["record"],
              "novashop_s3_effects":action,"novashop_verify_records":v,
              "novashop_verify_publication":c,"measured_resolution_memory":learned}
    with closing(connect()) as db:
        require(db.execute("PRAGMA integrity_check").fetchall()==[("ok",)])
        tables={x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        require(tables==set(expected)|{"novashop_verify_baseline","novashop_e34_publication"})
        for table,payload in expected.items():
            rows=db.execute("SELECT payload,payload_hash FROM "+table).fetchall()
            require(len(rows)==1 and json.loads(rows[0][0])==payload and rows[0][1]==digest(payload))
        baseline,=db.execute("SELECT baseline_sha256,payload FROM novashop_verify_baseline").fetchall()
        require(digest(json.loads(baseline[1]))==baseline[0]==v["baseline_sha256"])
        publication,=db.execute("SELECT episode_sha256,run_id,state,snapshot_sha256 FROM novashop_e34_publication").fetchall()
        require(publication[:3]==(review["observation_sha256"],rid,"COMMITTED"))
        require(db.execute("SELECT consumed_at FROM lab_admissions WHERE admission_id=?",(aid,)).fetchall()==[(state["consumed_at"],)])
    expected_catalog=[{"case":learned,"case_sha256":digest(learned)}]
    for key,ident in (("source_catalog",rid),("comparison_catalog",cid)):
        require(catalog_for_run(clock,ident)==r["private_learn"][key]
                and r["private_learn"][key]["cases"]==expected_catalog)
    # Explicitly hypothetical future lookup context; no new Run is created.
    future=(datetime.fromisoformat(learned["learned_at"])+timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    past=(datetime.fromisoformat(learned["learned_at"])-timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    query=["RUN-0000000000000000"];require(query[0] not in (rid,cid))
    evidence=[{"occurred_at":future}]
    refs=references(clock,NOVASHOP,query,evidence)
    require(len(refs)==1 and refs[0]["reference_id"]==case_id and refs[0]["sha256"]==digest(learned)
            and refs[0]["observed_evidence"] is False)
    for excluded in (rid,cid):
        require(references(clock,NOVASHOP,[excluded],evidence)==[])
    require(references(clock,NOVASHOP,query,[{"occurred_at":past}])==[])
    require(references(clock,"NODE-CI-ENT-NOVASHOP-POSTGRES",query,evidence)==[])
    for name,sha in pins.items():
        require(hashlib.sha256((root/name).read_bytes()).hexdigest()==sha)
    return {"classification":"NOVASHOP_RETAINED_REAL_LEARN_RAG_AUDIT","result":"PASS",
            "source_sha":source,"archive_run_id":archive_run,"archive_artifact_id":archive_artifact,
            "source_run_id":rid,"comparison_run_id":cid,"evidence_id":c["evidence"]["evidence_id"],
            "learn_case_id":case_id,"learn_case_sha256":digest(learned),
            "sqlite_integrity":"PASS","tables_checked":8,"references":refs,
            "exclusion_checks":4,"lookup_context":"HYPOTHETICAL_FUTURE_NOT_A_CREATED_RUN",
            "actual_recurrence_observed":False,"live_service_readback":False,
            "new_model_calls":0,"new_runs":0,"new_actions":0,"production_authorized":False,
            "demo_projection":{"classification":"HISTORICAL_LAB_REPLAY_ONLY",
                "s3_availability":[1,0,1],"review_state":review["state"],
                "models":[{"role":x["role"],"model":x["model"],"latency_ms":x["latency_ms"],
                           "tokens":x["total_tokens"],"status":x["status"]} for x in review["invocations"]],
                "publication_review_ms":r["publish_review_ms"],"remaining_budget_ms":r["remaining_budget_ms"],
                "temporal_attempts":r["temporal_history"]["activity_attempt"],
                "temporal_events":r["temporal_history"]["history_event_count"],"operator_cleanup":False,
                "verify_checks":v["checks"],"learn_status":"PERSISTED","action_authorized":False}}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("archive",type=Path);p.add_argument("--oci",action="store_true")
    args=p.parse_args();print(json.dumps(audit(args.archive,oci=args.oci),indent=2,sort_keys=True))
