"""NovaShop historical Learn candidate, no action authority or model training.
Private deployment-owned readers only. Reuse the existing resolution memory.
Never call from the fixture campaign. The final real-model gate must pass first.
"""
from contextlib import closing
from copy import deepcopy
import json
from model_attestation import SPECS
from ai_invocation_ledger import validate_receipt
from autonomous_resolution_memory import _remember_reference,load
from evidence_retrieval import index_references
from policy.lab_autonomy import digest
from novashop_s3_admission import require
from novashop_s3_effect import read_effect
from novashop_s3_verify import history_valid
from worker.v3_novashop_transport import validate_state

def validate_model_gate(report,review,attestations):
    expected=[{"model":name,"manifest_sha256":sha,"expected_digest":sha,
               "full_digest_preconfigured":True,"engine_version":"0.11.4"} for name,sha in SPECS]
    require(report.get("classification")=="NOVASHOP_E34_PHYSICAL_WORKER_LAB"
            and report.get("model_mode")=="PINNED_REAL_MODELS" and report.get("result")=="PASS"
            and type(report.get("real_model_invocations")) is int and report["real_model_invocations"]==2
            and type(report.get("fixture_model_invocations")) is int and report["fixture_model_invocations"]==0
            and report.get("model_digests_unchanged") is True
            and report.get("models")==attestations==expected)
    calls=[validate_receipt(c) for c in review["invocations"]]
    require([c["role"] for c in calls]==["ANALYST","CRITIC"]
            and [c["model"] for c in calls]==[s[0] for s in SPECS]
            and all(c["status"]=="VALIDATED" and c["prompt_version"]=="E34_V2"
                    and c["usage_source"]=="provider_reported" and c["total_tokens"]>0 for c in calls)
            and review["state"]=="OBSERVATION_SUPPORTED" and review["receipt_persisted"] is True)
    return True

def read_completed_review(connect,original,review_id):
    """Read immutable completed journal without renewing the live fault deadline."""
    with closing(connect()) as db:
        row=db.execute("SELECT run_id,snapshot_sha256,payload,payload_hash FROM novashop_live_review WHERE review_id=?",(review_id,)).fetchone()
    require(row is not None and row[2] is not None and row[0]==original["run"]["run_id"]
            and row[1]==digest(original))
    review=json.loads(row[2])
    require(digest(review)==row[3] and review["review_id"]==review_id
            and review["receipt_sha256"]==digest({k:v for k,v in review.items() if k!="receipt_sha256"})
            and review["evidence_sha256"]==digest(original["evidence"])
            and review["observation_sha256"]==original["observations"]["FAULT"]["observation_sha256"])
    return review

def validate_candidate(report,*,connect,journal,verify,comparison,read_original,read_history,read_models):
    """Compute historical reference from real, independently re-read sources.
    No publication, mutation or causal inference in this validator.
    """
    report=deepcopy(report)
    # Reject fixture and unsuccessful campaigns before any database or network read.
    require(report.get("classification")=="NOVASHOP_E34_PHYSICAL_WORKER_LAB"
            and report.get("model_mode")=="PINNED_REAL_MODELS" and report.get("result")=="PASS"
            and report.get("policy_admission_consumed") is True and report.get("aiops_worker_executed") is True
            and report.get("operator_cleanup_performed") is False and report.get("production_authorized") is False
            and report.get("private_verify_attested") is True)
    aid=report["admission"]["record"]["admission_id"]
    original=deepcopy(read_original());run=original["run"];rid=run["run_id"]
    action=read_effect(journal,aid);state=journal.read(aid);binding=action["binding"]
    args={k:action[k] for k in ("admission_id","admission_sha256","review_id","plan_sha256")}
    require(validate_state(state,run,args,consumed=True,expected_oci_image=journal._owner.expected_oci_image)==binding and action==report["worker_effect"]
            and state==report["admission_after"] and digest(action)==report["worker_effect_sha256"])
    review=read_completed_review(connect,original,binding["review_id"])
    models=deepcopy(read_models())
    validate_model_gate(report,review,models)
    ids=sorted(e["evidence_id"] for e in original["evidence"])
    require(review==report["review"]["review"] and report["review"]["run"]==run
            and report["review"]["evidence"]==original["evidence"]
            and review["receipt_sha256"]==binding["review_receipt_sha256"]
            and review["analyst"]=={"candidate_id":"C001","evidence_ids":ids,"verdict":"SELECT_CANDIDATE"}
            and review["critic"]=={"candidate_id":"C001","evidence_ids":ids,"verdict":"AGREE_CANDIDATE"})
    history=deepcopy(read_history());history_valid(history,rid,action)
    require({k:v for k,v in history.items() if k!="result"}==report["temporal_history"])
    v=verify.read(aid,journal);c=comparison.read(aid)
    require(v==report["private_verify"] and c==report["verify_comparison"]
            and v["status"]==c["status"]=="RECOVERED"
            and v["classification"]=="NOVASHOP_S3_PRIVATE_VERIFY"
            and v["operator_cleanup_performed"] is False
            and v["action_receipt_sha256"]==digest(action)
            and v["history_sha256"]==history["history_sha256"]
            and v["run_id"]==c["original_run_id"]==rid
            and c["verify_sha256"]==digest(v)==report["private_verify_sha256"]
            and set(v["checks"])=={"s3_available","three_media_intact","witness_intact","order_replayed","catalog_available"}
            and all(x is True for x in v["checks"].values())
            and all(x["production_authorized"] is False for x in (v,c)))
    old=index_references(original["evidence"]);new=index_references([c["evidence"]])
    cid=c["comparison_run"]["run_id"]
    require(len(old)==3 and len(new)==1 and not set(old)&set(new) and cid!=rid)
    require(read_original()==original and read_history()==history and read_models()==models
            and journal.read(aid)==state and read_effect(journal,aid)==action
            and read_completed_review(connect,original,binding["review_id"])==review
            and verify.read(aid,journal)==v and comparison.read(aid)==c)
    return {"classification":"SYNTHETIC_MEASURED_RESOLUTION_REFERENCE",
            "source_run_id":rid,"comparison_run_id":cid,"incident_id":run["incident_id"],
            "review_id":binding["review_id"],"incident_type":"NOVASHOP_S3_DOWN",
            "scope":binding["lab_action"]["resource"],"action":binding["lab_action"]["action"],
            "measurement_classification":"NOVASHOP_PHYSICAL_LAB_MEASUREMENT",
            "plan_sha256":binding["plan_sha256"],"review_receipt_sha256":review["receipt_sha256"],
            "action_receipt_sha256":digest(action),"policy_readback_sha256":digest(state),
            "verification_sha256":digest(v),"temporal_history_sha256":history["history_sha256"],
            "model_attestations":models,"outcome":"RECOVERED","measurements":v["measurements"],
            "original_evidence":[old[k] for k in sorted(old)],"comparison_evidence":[new[k] for k in sorted(new)],
            "root_cause":"UNKNOWN","causality_established":False,"observed_evidence":False,
            "production_authorized":False,"action_authorized":False,"operational_decision":"DENY"}

def remember_novashop(clock,report,**readers):
    content=validate_candidate(report,**readers)
    result=_remember_reference(clock,content)
    require(load(clock,result["case_id"])==result)
    return result
