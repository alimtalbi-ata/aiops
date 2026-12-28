"""Advisory review of server-owned dependency proxy archives; no action authority."""
from copy import deepcopy
from dual_model_advisory import config, call, _validate, AdvisoryRejection
from dgx_advisory import review_pair, invoke, validate_call, pair_hash, MODELED_PROMPT_VERSION
from enterprise_context import digest
from evidence_retrieval import index_references
from recovery_verify import verify_component_archive
from dependency_component_archive import ROOTS, PHASES

def review(read_context, run_id, analyst_provider, critic_provider, *, timeout_seconds=120,router=None):
    a,c=review_pair(analyst_provider,critic_provider,router)
    if a["model"]==c["model"] or a["endpoint"]==c["endpoint"] or type(timeout_seconds) is not int or not 1<=timeout_seconds<=120:
        raise ValueError("distinct bounded providers required")
    proof=verify_component_archive(read_context,run_id)
    if proof["incident_type"] not in ROOTS:
        raise ValueError("unsupported dependency archive")
    refs=index_references(proof["evidence"])
    if len(refs)!=3:
        raise ValueError("exact archived evidence required")
    aliases={f"E{i+1:03d}":key for i,key in enumerate(sorted(refs))}
    candidate={"candidate_id":"C001","evidence_ids":sorted(aliases),
               "incident_type":proof["incident_type"],"measurement_classification":proof["measurement_classification"],
               "successful_probes":{p:proof["measurements"][p]["successes"] for p in PHASES},
               "probes_per_phase":5}
    wire={"classification":"SYNTHETIC_DEPENDENCY_ARCHIVE_ONLY","candidates":[candidate]}
    out={"classification":"SYNTHETIC_DEPENDENCY_ARCHIVE_MODEL_REVIEW","run_id":run_id,
         "incident_id":proof["incident_id"],"incident_type":proof["incident_type"],
         "archive_sha256":digest(proof),"receipt_sha256":proof["receipt_sha256"],
         "component_verdict":proof["component_verdict"],"evidence":proof["evidence"],
         "state":"UNKNOWN","analyst":None,"critic":None,"invocations":[],
         "root_cause":"UNKNOWN","confidence":None,"causality_established":False,
         "model_independence_attested":False,"worker_action_verified":False,"learn_eligible":False,
         "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
    def finish():
        if verify_component_archive(read_context,run_id)!=proof:
            raise ValueError("dependency archive changed during model review")
        return {**out,"review_sha256":digest(out)}
    selected=None
    for role,provider in (("ANALYST",a),("CRITIC",c)):
        payload=deepcopy(wire)
        if role=="CRITIC":payload["analyst_selection"]=deepcopy(selected)
        answer,receipt=invoke(router,call,role,provider,payload,timeout_seconds,domain="DEPENDENCY_ARCHIVE_V1")
        if receipt["status"]=="RECEIVED":
            try:valid=_validate(answer,{"C001":candidate},role,"C001" if role=="CRITIC" else None)
            except AdvisoryRejection as exc:receipt.update(status="REJECTED",rejection_code=str(exc))
            else:receipt["status"]="VALIDATED"
        out["invocations"].append(validate_call(receipt,"E31_V1",pair_hash(a,c,router)))
        if receipt["status"]!="VALIDATED":return finish()
        selected=valid
        out[role.lower()]={**valid,"evidence_ids":sorted(aliases[e] for e in valid["evidence_ids"])}
        if valid["verdict"]=="ABSTAIN":return finish()
    out["state"]="OBSERVATION_SUPPORTED" if out["critic"]["verdict"]=="AGREE_CANDIDATE" else "DISPUTED"
    return finish()
