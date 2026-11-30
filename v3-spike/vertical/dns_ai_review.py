"""DNS-specific model review, no execution or authorization."""
from dual_model_advisory import config,call,_validate,AdvisoryRejection
from ai_invocation_ledger import validate_receipt
from enterprise_context import digest
from evidence_retrieval import index_references
from copy import deepcopy

def checked(load):
    data=deepcopy(load())
    if (digest({k:v for k,v in data.items() if k!="diagnostic_sha256"})!=data["diagnostic_sha256"]
            or data["classification"]!="SYNTHETIC_DNS_DIAGNOSTIC_INPUT" or data["state"] not in ("UNKNOWN","CANDIDATE_ONLY")
            or data["production_authorized"] is not False or data["action_authorized"] is not False
            or data["operational_decision"]!="DENY" or data["root_cause"]!="UNKNOWN" or data["causality_established"] is not False):
        raise ValueError("unverified DNS diagnostic")
    return data

def review(load,analyst_provider,critic_provider,*,timeout_seconds=120):
    a,c=config(analyst_provider),config(critic_provider)
    if a["model"]==c["model"] or a["endpoint"]==c["endpoint"] or type(timeout_seconds) is not int or not 1<=timeout_seconds<=120:
        raise ValueError("distinct bounded providers required")
    data=checked(load)
    result={"classification":"SYNTHETIC_DNS_DUAL_MODEL_REVIEW","run_id":data["run_id"],"incident_id":data["incident_id"],
        "diagnostic_sha256":data["diagnostic_sha256"],"state":"UNKNOWN","analyst":None,"critic":None,
        "invocations":[],"observed_evidence":data["evidence"],"root_cause":"UNKNOWN","confidence":None,
        "causality_established":False,"model_independence_attested":False,"action_authorized":False,
        "production_authorized":False,"operational_decision":"DENY"}
    def finish():
        if checked(load)!=data:raise ValueError("DNS context changed during review")
        return {**result,"review_sha256":digest(result)}
    if data["state"]!="CANDIDATE_ONLY":return finish()
    candidate=data["candidate"];refs=index_references(data["evidence"])
    if (len(refs)!=2 or index_references(candidate["evidence"])!=refs or candidate["action_authorized"] is not False
            or candidate["baseline_failure_rate_pct"]!=0 or candidate["incident_failure_rate_pct"]!=100
            or candidate["hypothesis"]!="DNS_RESOLUTION_SERVFAIL_OBSERVED"
            or candidate["resolution_candidate"]!="RESET_LAB_DNS_FIXTURE"
            or candidate["implementation_status"]!="CONTROLLER_FIXTURE_ONLY"):
        raise ValueError("invalid candidate")
    aliases={f"E{i+1:03d}":key for i,key in enumerate(sorted(refs))}
    wire={"candidate_id":"C001","evidence_ids":sorted(aliases),"baseline_expected_a":5,"incident_servfail":5,
          "asset_type":"dns","hypothesis":candidate["hypothesis"],"resolution_candidate":candidate["resolution_candidate"]}
    context={"classification":"SYNTHETIC_DNS_LAB_ONLY","candidates":[wire]}
    selected=None
    for role,provider in (("ANALYST",a),("CRITIC",c)):
        payload=context if role=="ANALYST" else {**context,"analyst_selection":selected}
        output,receipt=call(role,provider,payload,timeout_seconds,domain="DNS_V1")
        if receipt["status"]=="RECEIVED":
            try:valid=_validate(output,{"C001":wire},role,"C001" if role=="CRITIC" else None)
            except AdvisoryRejection as exc:receipt.update(status="REJECTED",rejection_code=str(exc))
            else:receipt["status"]="VALIDATED"
        result["invocations"].append(validate_receipt(receipt))
        if receipt["status"]!="VALIDATED":return finish()
        selected=valid
        result[role.lower()]={**valid,"evidence_ids":sorted(aliases[e] for e in valid["evidence_ids"])}
        if valid["verdict"]=="ABSTAIN":return finish()
    result["state"]="CANDIDATE_ONLY" if result["critic"]["verdict"]=="AGREE_CANDIDATE" else "DISPUTED"
    return finish()
