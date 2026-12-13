"""Private Redis LAB Learn adapter, inactive until verified comparison is published.

All readers must be deployment-owned; no external report or caller-supplied
historical reference is accepted by an HTTP endpoint. No new action, inference,
causal conclusion or product Learn eligibility.
"""
from copy import deepcopy
import os
import re
from ai_invocation_ledger import validate_receipt
from autonomous_resolution_memory import _remember_reference,load,catalog_for_run
from evidence_retrieval import index_references
from model_attestation import SPECS
from novashop_redis_recovery import digest,require

SCOPE="NODE-CI-ENT-NOVASHOP-REDIS"
ACTION="RESTORE_NOVASHOP_REDIS_ONE_REPLICA"
PROFILE="NOVASHOP_REDIS_SWARM_LAB_V1"
MEASUREMENT="NOVASHOP_REDIS_PHYSICAL_LAB_MEASUREMENT"
CHECKS={"redis_available","postgres_available","catalog_available","two_orders_replayed","no_operator_fallback"}

def validate_candidate(read_record,read_comparison,read_review,read_policy):
    """Read each already-validated source twice before deriving the reference."""
    require(all(callable(f) for f in (read_record,read_comparison,read_review,read_policy)))
    v=deepcopy(read_record()); aid=v["admission_id"]; rid=v["run_id"]
    require(v["classification"]=="NOVASHOP_REDIS_PRIVATE_RECOVERY_COMPARISON"
            and v["status"]=="RECOVERED" and v["root_cause"]=="UNKNOWN"
            and v["operational_decision"]=="DENY" and set(v["checks"])==CHECKS
            and all(x is True for x in v["checks"].values())
            and all(v[k] is False for k in ("causality_established","action_authorized","production_authorized","aiops_verify_attested","learn_eligible")))
    c=deepcopy(read_comparison(aid)); run=c["comparison_run"]; cid=run["run_id"]
    require(c["classification"]=="NOVASHOP_REDIS_RECOVERY_EVIDENCE_COMPARISON"
            and c["original_run_id"]==rid and c["verify_sha256"]==digest(v)
            and c["status"]=="RECOVERED" and cid!=rid and run["incident_id"]!=v["incident_id"]
            and all(re.fullmatch(r"RUN-[A-F0-9]{16}",x) for x in (rid,cid))
            and run["mode"]=="DEMO" and run["scenario_id"]=="CI-INGEST" and run["status"]=="CREATED"
            and all(c[k] is False for k in ("production_authorized","action_authorized","aiops_verify_attested","learn_eligible")))
    old=index_references(v["original_evidence"]); new=index_references([c["evidence"]])
    require(len(old)==len(new)==1 and not set(old)&set(new)
            and all(re.fullmatch(r"EVD-[A-F0-9]{16}",k) for k in (*old,*new)))
    p=deepcopy(read_policy(aid)); row=p["record"]; b=row["binding"]
    require(p["consumed_at"] is not None and row["classification"]=="LAB_POLICY_ADMISSION"
            and row["admission_id"]==aid and p["admission_sha256"]==v["admission_sha256"]==digest(row)
            and b["run_id"]==b["workflow_id"]==rid and b["incident_id"]==v["incident_id"]
            and b["profile"]==b["rule"]==PROFILE and b["incident_type"]=="NOVASHOP_REDIS_DOWN"
            and b["lab_action"]["resource"]=="novashop-redis" and b["lab_action"]["action"]==ACTION
            and type(b["max_attempts"]) is int and b["max_attempts"]==1
            and row["operational_decision"]=="DENY" and row["production_authorized"] is False
            and row["executed_on_host"] is False)
    source=deepcopy(read_review(b["review_id"],rid))
    require(type(source) is dict and set(source)=={"receipt","record"})
    review=source["receipt"]; record=source["record"]; out=review["assessment"]
    require(type(record) is dict and set(record)=={"classification","review_id","run_id","preflight","candidate","assessment","review_completed_at"}
            and record["classification"]=="NOVASHOP_E34_RETAINED_ADVISORY_LEDGER"
            and record["review_id"]==review["review_id"]==b["review_id"]
            and record["run_id"]==rid and record["assessment"]==out
            and record["review_completed_at"]==review["review_completed_at"]
            and digest(record)==review["receipt_sha256"])
    candidate=record["candidate"]
    require(candidate["candidate_sha256"]==b["plan_sha256"]
            and candidate["context_sha256"]==b["context_sha256"]
            and candidate["run_id"]==rid and candidate["incident_id"]==v["incident_id"]
            and candidate["evidence"]==v["original_evidence"]
            and candidate["profile"]==PROFILE and candidate["resource"]=="novashop-redis"
            and candidate["candidate_action"]==ACTION
            and candidate["candidate_sha256"]==digest({k:x for k,x in candidate.items() if k!="candidate_sha256"}))
    from novashop_redis_review import validate_redis_review
    require(validate_redis_review(record["preflight"],candidate,out)==out)
    expected=[{"model":name,"manifest_sha256":sha,"expected_digest":sha,"full_digest_preconfigured":True,
               "engine_version":"0.11.4"} for name,sha in SPECS]
    require(review["review_id"]==b["review_id"] and review["receipt_sha256"]==b["review_receipt_sha256"]==v["review_receipt_sha256"]
            and review["receipt_persisted"] is True and review["operational_decision"]=="DENY"
            and all(review[k] is False for k in ("live_freshness_attested","action_authorized","production_authorized"))
            and out["classification"]=="NOVASHOP_REDIS_PREACTION_MODEL_EXPERIMENT"
            and out["run_id"]==rid and out["incident_id"]==v["incident_id"]
            and out["candidate_sha256"]==b["plan_sha256"]
            and out["review_sha256"]==digest({k:x for k,x in out.items() if k!="review_sha256"})
            and out["state"]=="OBSERVATION_SUPPORTED" and out["models"]==expected
            and out["model_digests_unchanged"] is True and out["root_cause"]=="UNKNOWN"
            and out["action_authorized"] is False and out["production_authorized"] is False
            and out["operational_decision"]=="DENY")
    calls=out["invocations"]
    require(type(calls) is list and len(calls)==2
            and [r["role"] for r in calls]==["ANALYST","CRITIC"]
            and [r["model"] for r in calls]==[x[0] for x in SPECS]
            and all(validate_receipt(r)==r and r["status"]=="VALIDATED" and r["prompt_version"]=="E34_V1"
                    and r["usage_source"]=="provider_reported" and r["total_tokens"]>0
                    and r["request_count"]==1 and r["retry_count"]==0 for r in calls)
            and out["analyst"]=={"candidate_id":"C001","evidence_ids":["O001","O002","O003"],"verdict":"SELECT_CANDIDATE"}
            and out["critic"]=={"candidate_id":"C001","evidence_ids":["O001","O002","O003"],"verdict":"AGREE_CANDIDATE"})
    require(all(re.fullmatch(r"[a-f0-9]{64}",s) for s in (v["effect_sha256"],v["recovery_sha256"],v["temporal_history_sha256"],b["plan_sha256"],review["receipt_sha256"])))
    require(read_record()==v and read_comparison(aid)==c and read_policy(aid)==p
            and read_review(b["review_id"],rid)==source)
    return {"classification":"SYNTHETIC_MEASURED_RESOLUTION_REFERENCE","source_run_id":rid,
            "comparison_run_id":cid,"incident_id":v["incident_id"],"review_id":b["review_id"],
            "incident_type":"NOVASHOP_REDIS_DOWN","scope":SCOPE,"action":ACTION,
            "measurement_classification":MEASUREMENT,"plan_sha256":b["plan_sha256"],
            "review_receipt_sha256":review["receipt_sha256"],"action_receipt_sha256":v["effect_sha256"],
            "policy_readback_sha256":digest(p),"verification_sha256":digest(v),
            "recovery_sha256":v["recovery_sha256"],"temporal_history_sha256":v["temporal_history_sha256"],
            "model_attestations":expected,"outcome":"RECOVERED","measurements":v["measurements"],
            "original_evidence":list(old.values()),"comparison_evidence":list(new.values()),
            "root_cause":"UNKNOWN","causality_established":False,"observed_evidence":False,
            "production_authorized":False,"action_authorized":False,"operational_decision":"DENY"}

def remember_redis(clock,**readers):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("NOVASHOP_REDIS_LEARN")=="1")
    content=validate_candidate(**readers)
    result=_remember_reference(clock,content)
    require(load(clock,result["case_id"])==result)
    expected=[{"case":result,"case_sha256":digest(result)}]
    for rid in (content["source_run_id"],content["comparison_run_id"]):
        require(catalog_for_run(clock,rid)["cases"]==expected)
    return result
