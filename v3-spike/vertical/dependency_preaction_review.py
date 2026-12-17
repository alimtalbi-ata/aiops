"""Bounded live dependency review; no persisted Evidence, admission or action."""
from copy import deepcopy
from dependency_preaction import PreactionOwner
from dependency_component_archive import digest, require
from dual_model_advisory import config, call, _validate, AdvisoryRejection
from ai_invocation_ledger import validate_receipt

def review(owner, receipt, analyst_provider, critic_provider, *, timeout_seconds=50):
    """Preserve the existing advisory API and receipt shape."""
    return review_with_observations(owner, receipt, analyst_provider, critic_provider,
                                    timeout_seconds=timeout_seconds)["review"]

def review_with_observations(owner, receipt, analyst_provider, critic_provider, *, timeout_seconds=50):
    """Retain the exact O003 probe shown to the models, not a later substitute."""
    require(type(owner) is PreactionOwner and type(timeout_seconds) is int and 1<=timeout_seconds<=60,
            "deployment owner and bounded timeout required")
    a,c=config(analyst_provider),config(critic_provider)
    require(a["model"]!=c["model"] and a["endpoint"]!=c["endpoint"],"distinct configured providers required")
    receipt=deepcopy(receipt)
    initial=owner.read_for_review(receipt)
    obs=receipt["observation"]
    aliases=["O001","O002","O003"]
    candidate={"candidate_id":"C001","evidence_ids":aliases,
               "incident_type":obs["incident_type"],"measurement_classification":obs["measurement_classification"],
               "successful_probes":{"baseline":obs["baseline"]["successes"],"incident":obs["incident"]["successes"],
                                    "fresh":initial["fresh_probe"]["successes"]},"probes_per_phase":5}
    wire={"classification":"SYNTHETIC_LIVE_DEPENDENCY_OBSERVATION_ONLY","candidates":[candidate]}
    out={"classification":"SYNTHETIC_DEPENDENCY_PREACTION_MODEL_REVIEW","incident_type":obs["incident_type"],
         "resource":obs["resource"],"target_id":obs["target_id"],"observation_sha256":receipt["observation_sha256"],
         "observation_aliases":{"O001":digest(obs["baseline"]),"O002":digest(obs["incident"]),
                                "O003":digest(initial["fresh_probe"])},
         "state":"UNKNOWN","analyst":None,"critic":None,"invocations":[],
         "persisted_evidence":False,"root_cause":"UNKNOWN","confidence":None,"causality_established":False,
         "model_independence_attested":False,"worker_action_verified":False,"learn_eligible":False,
         "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
    selected=None
    for role,provider in (("ANALYST",a),("CRITIC",c)):
        owner.read_for_review(receipt)
        payload=deepcopy(wire)
        if role=="CRITIC":payload["analyst_selection"]=deepcopy(selected)
        budget=owner.review_timeout(receipt,timeout_seconds)
        answer,inv=call(role,provider,payload,budget,domain="DEPENDENCY_PREACTION_V1")
        owner.read_for_review(receipt)
        require(inv["role"]==role and inv["model"]==provider["model"] and inv["prompt_version"]=="E32_V1",
                "invocation identity mismatch")
        if inv["status"]=="RECEIVED":
            try:valid=_validate(answer,{"C001":candidate},role,"C001" if role=="CRITIC" else None)
            except AdvisoryRejection as exc:inv.update(status="REJECTED",rejection_code=str(exc))
            else:inv["status"]="VALIDATED"
        out["invocations"].append(validate_receipt(inv))
        if inv["status"]!="VALIDATED":break
        selected=valid
        out[role.lower()]={"candidate_id":valid["candidate_id"],"observation_aliases":valid["evidence_ids"],"verdict":valid["verdict"]}
        if valid["verdict"]=="ABSTAIN":break
    critic=out["critic"]
    if critic is not None:
        out["state"]={"AGREE_CANDIDATE":"OBSERVATION_SUPPORTED","CHALLENGE_CANDIDATE":"DISPUTED"}.get(critic["verdict"],"UNKNOWN")
    owner.read_for_review(receipt)
    return {"review":{**out,"review_sha256":digest(out)}, "fresh_probe":deepcopy(initial["fresh_probe"])}
