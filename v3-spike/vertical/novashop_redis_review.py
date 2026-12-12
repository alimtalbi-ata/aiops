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
    return {**result,"review_sha256":digest(result)}
