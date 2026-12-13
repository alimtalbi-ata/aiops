"""Real-model Redis observation review. Local aliases are not persisted Evidence.
No action grant, no product ledger assertion, no root-cause claim.
"""
from copy import deepcopy
import time
from ai_invocation_ledger import validate_receipt
from dual_model_advisory import call, config, _validate, AdvisoryRejection
from enterprise_context import digest
from novashop_admission_contract import prepare_candidate
from model_attestation import SPECS, attest

def review_redis(preflight,candidate,ports,model_manifests):
    if (type(ports) is not tuple or len(ports)!=2 or len(set(ports))!=2
        or any(type(p) is not int or not 1024<=p<=65535 for p in ports)):
        raise ValueError("distinct local model endpoints required")
    if [attest(p,*spec) for p,spec in zip(ports,SPECS)]!=model_manifests:
        raise ValueError("model identity changed before review")
    if prepare_candidate(preflight,candidate["target"])!=candidate:
        raise ValueError("expired or foreign initial candidate")
    item={"candidate_id":"C001","evidence_ids":["O001","O002","O003"],
          "redis_initial":preflight["original"]["value"],"redis_repeat":preflight["fresh_redis"]["value"],
          "postgres_available":preflight["postgres"]["value"]}
    wire={"classification":"NOVASHOP_REDIS_INITIAL_OBSERVATIONS_ONLY","candidates":[item]}
    result={"classification":"NOVASHOP_REDIS_PREACTION_MODEL_EXPERIMENT",
            "run_id":candidate["run_id"],"incident_id":candidate["incident_id"],
            "candidate_sha256":candidate["candidate_sha256"],"context_sha256":digest(wire),
            "observation_aliases":{"O001":digest(preflight["original"]),"O002":digest(preflight["fresh_redis"]),
                                   "O003":digest(preflight["postgres"])},
            "models":model_manifests,"state":"UNKNOWN","analyst":None,"critic":None,"invocations":[],
            "action_authorized":False,"production_authorized":False,"operational_decision":"DENY",
            "root_cause":"UNKNOWN","receipt_persisted_in_aiops_ledger":False}
    start=time.monotonic_ns()
    selected=None
    for role,port,spec in zip(("ANALYST","CRITIC"),ports,SPECS):
        payload=deepcopy(wire)
        if role=="CRITIC": payload["analyst_selection"]=deepcopy(selected)
        provider=config({"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":spec[0]})
        answer,receipt=call(role,provider,payload,55,domain="NOVASHOP_REDIS_REVIEW_V1")
        if receipt["status"]=="RECEIVED":
            try: valid=_validate(answer,{"C001":item},role,"C001" if role=="CRITIC" else None)
            except AdvisoryRejection as exc: receipt.update(status="REJECTED",rejection_code=str(exc))
            else: receipt["status"]="VALIDATED"
        result["invocations"].append(validate_receipt(receipt))
        if receipt["status"]!="VALIDATED": break
        result[role.lower()]=valid
        if valid["verdict"]=="ABSTAIN": break
        selected=valid
    result["model_digests_unchanged"]=[attest(p,*spec) for p,spec in zip(ports,SPECS)]==model_manifests
    if not result["model_digests_unchanged"]: raise ValueError("model identity changed")
    if result["critic"] is not None:
        result["state"]={"AGREE_CANDIDATE":"OBSERVATION_SUPPORTED","CHALLENGE_CANDIDATE":"DISPUTED"}.get(result["critic"]["verdict"],"UNKNOWN")
    result["elapsed_ns"]=time.monotonic_ns()-start
    return validate_redis_review(preflight,candidate,{**result,"review_sha256":digest(result)})

def validate_redis_review(preflight,candidate,result):
    """Independently verify retained E34 advisory fields, never confer authority."""
    if prepare_candidate(preflight,candidate["target"],clock=lambda:preflight["freshness_checked_at"])!=candidate:
        raise ValueError("foreign initial candidate")
    item={"candidate_id":"C001","evidence_ids":["O001","O002","O003"],
          "redis_initial":preflight["original"]["value"],"redis_repeat":preflight["fresh_redis"]["value"],
          "postgres_available":preflight["postgres"]["value"]}
    wire={"classification":"NOVASHOP_REDIS_INITIAL_OBSERVATIONS_ONLY","candidates":[item]}
    expected={"classification":"NOVASHOP_REDIS_PREACTION_MODEL_EXPERIMENT",
              "run_id":candidate["run_id"],"incident_id":candidate["incident_id"],
              "candidate_sha256":candidate["candidate_sha256"],"context_sha256":digest(wire),
              "observation_aliases":{"O001":digest(preflight["original"]),"O002":digest(preflight["fresh_redis"]),
                                     "O003":digest(preflight["postgres"])},
              "models":[{"model":name,"manifest_sha256":sha,"expected_digest":sha,
                         "full_digest_preconfigured":True,"engine_version":"0.11.4"} for name,sha in SPECS],
              "action_authorized":False,"production_authorized":False,"operational_decision":"DENY",
              "root_cause":"UNKNOWN","receipt_persisted_in_aiops_ledger":False,"model_digests_unchanged":True}
    if (type(result) is not dict or set(result)!=set(expected)|{"state","analyst","critic","invocations","elapsed_ns","review_sha256"}
        or any(type(result[k]) is not type(v) or result[k]!=v for k,v in expected.items())
        or result["review_sha256"]!=digest({k:v for k,v in result.items() if k!="review_sha256"})
        or type(result["elapsed_ns"]) is not int or result["elapsed_ns"]<0):
        raise ValueError("invalid retained Redis advisory binding")
    calls=result["invocations"]
    if type(calls) is not list or [c["role"] for c in calls] not in (["ANALYST"],["ANALYST","CRITIC"]):
        raise ValueError("invalid Redis call sequence")
    for i,role in enumerate(("analyst","critic")):
        receipt=calls[i] if i<len(calls) else None
        answer=result[role]
        if receipt is not None and (validate_receipt(receipt)!=receipt or receipt["model"]!=SPECS[i][0]
                                    or receipt["prompt_version"]!="E34_V1"):
            raise ValueError("foreign Redis invocation")
        if receipt is None or receipt["status"]!="VALIDATED":
            if answer is not None: raise ValueError("unvalidated Redis answer")
        else:
            _validate(answer,{"C001":item},role.upper(),"C001" if i else None)
    if len(calls)==2 and (result["analyst"] is None or result["analyst"]["verdict"]!="SELECT_CANDIDATE"):
        raise ValueError("critic without selected analyst")
    if len(calls)==1 and result["analyst"] is not None and result["analyst"]["verdict"]=="SELECT_CANDIDATE":
        raise ValueError("missing critic invocation")
    expected_state={"AGREE_CANDIDATE":"OBSERVATION_SUPPORTED","CHALLENGE_CANDIDATE":"DISPUTED"}.get(
        result["critic"]["verdict"] if result["critic"] else None,"UNKNOWN")
    if result["state"]!=expected_state: raise ValueError("invalid Redis advisory verdict")
    return result
