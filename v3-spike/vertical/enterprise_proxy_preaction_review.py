"""Fresh local observation review only. No admission, execution or persisted Evidence."""
from copy import deepcopy
from enterprise_proxy_preaction import EnterprisePreactionOwner,DENIED
from lab_enterprise_component_proxies import count,digest,require
from dual_model_advisory import config,call,_validate,AdvisoryRejection
from ai_invocation_ledger import validate_receipt


def review(owner,receipt,analyst_provider,critic_provider,*,timeout_seconds=60):
    require(type(owner) is EnterprisePreactionOwner and type(timeout_seconds) is int
            and 1<=timeout_seconds<=60,"deployment owner and bounded timeout required")
    a,c=config(analyst_provider),config(critic_provider)
    require(a["model"]!=c["model"] and a["endpoint"]!=c["endpoint"],"distinct providers required")
    receipt=deepcopy(receipt)
    initial=owner.begin_review(receipt)
    obs=receipt["observation"]
    fresh=deepcopy(initial["fresh_probe"])
    aliases={"O001":digest(obs["baseline"]),"O002":digest(obs["incident"]),"O003":digest(fresh)}
    candidate={"candidate_id":"C001","evidence_ids":sorted(aliases),
               "incident_type":obs["incident_type"],"measurement_classification":obs["measurement_classification"],
               "successful_probes":{"baseline":count(obs["baseline"],"SUCCESS"),
                                    "incident":count(obs["incident"],"UNAVAILABLE"),
                                    "fresh":count(fresh,"UNAVAILABLE")},"probes_per_phase":5}
    if obs["incident_type"] == "VCENTER_API_DOWN":
        # _sample accepts only HTTP 200 + healthy or HTTP 503 for these
        # validated phases. Bind each measured count to its evidence alias.
        candidate["scope"] = "Loopback GET /health availability only"
        candidate["http_observations"] = {
            alias: {"phase": phase, "healthy_200": successes,
                    "unavailable_503": len(probe["samples"]) - successes}
            for alias, phase, probe in (("O001", "baseline", obs["baseline"]),
                                        ("O002", "incident", obs["incident"]),
                                        ("O003", "fresh", fresh))
            for successes in (candidate["successful_probes"][phase],)
        }
    wire={"classification":"SYNTHETIC_LIVE_ENTERPRISE_PROXY_ONLY","candidates":[candidate]}
    out={"classification":"SYNTHETIC_ENTERPRISE_PROXY_PREACTION_MODEL_REVIEW",
         "owner_id":obs["owner_id"],"target_id":obs["target_id"],"incident_type":obs["incident_type"],
         "resource":obs["resource"],"observation_sha256":receipt["observation_sha256"],
         "observation_aliases":aliases,"state":"UNKNOWN","analyst":None,"critic":None,
         "invocations":[],"persisted_evidence":False,"root_cause":"UNKNOWN","confidence":None,
         "causality_established":False,"model_independence_attested":False,
         "worker_action_verified":False,"learn_eligible":False,**DENIED}
    selected=None
    for role,provider in (("ANALYST",a),("CRITIC",c)):
        owner.read_for_review(receipt)
        payload=deepcopy(wire)
        if role=="CRITIC":payload["analyst_selection"]=deepcopy(selected)
        budget=owner.review_timeout(receipt,timeout_seconds)
        answer,inv=call(role,provider,payload,budget,domain="ENTERPRISE_PROXY_PREACTION_V1")
        # Socket timeout is not a hard end-to-end deadline. Never accept a late result.
        owner.read_for_review(receipt)
        require(inv["role"]==role and inv["model"]==provider["model"] and inv["prompt_version"]=="E33_V2",
                "invocation identity mismatch")
        if inv["status"]=="RECEIVED":
            try:selected=_validate(answer,{"C001":candidate},role,"C001" if role=="CRITIC" else None)
            except AdvisoryRejection as exc:inv.update(status="REJECTED",rejection_code=str(exc))
            else:inv["status"]="VALIDATED"
        out["invocations"].append(validate_receipt(inv))
        if inv["status"]!="VALIDATED":break
        out[role.lower()]={"candidate_id":selected["candidate_id"],
                           "observation_aliases":selected["evidence_ids"],"verdict":selected["verdict"]}
        if selected["verdict"]=="ABSTAIN":break
    critic=out["critic"]
    if critic is not None:
        out["state"]={"AGREE_CANDIDATE":"OBSERVATION_SUPPORTED","CHALLENGE_CANDIDATE":"DISPUTED"}.get(critic["verdict"],"UNKNOWN")
    owner.read_for_review(receipt)
    # Returned bundle is diagnostic data, not a capability. Keep original O003.
    return owner._record_review(receipt,{"review":{**out,"review_sha256":digest(out)},"fresh_probe":fresh})
