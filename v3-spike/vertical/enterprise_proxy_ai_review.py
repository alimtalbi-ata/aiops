"""Advisory Analyst/Critic review of four persisted enterprise proxy Evidence.

Historical observation compatibility only, not a root cause or live Verify.
The caller supplies a trusted server-owned read_context, never model output.
"""
from copy import deepcopy
import re
from dual_model_advisory import config, call, _validate, AdvisoryRejection
from ai_invocation_ledger import validate_receipt
from evidence_retrieval import index_references
from enterprise_proxy_archive import read_archive, require
from lab_enterprise_component_proxies import count, digest, KINDS


def proof(read_context, run_id):
    require(type(run_id) is str and re.fullmatch(r"RUN-[A-F0-9]{16}",run_id), "canonical run required")
    core, ctx = deepcopy(read_context(run_id))
    run = core["run"]
    require(run["run_id"] == run_id and run["mode"] == "DEMO"
            and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",run["incident_id"])
            and core["production_authorized"] is False
            and ctx["classification"] == "SYNTHETIC_LAB_CONTEXT"
            and ctx["run_id"] == run_id and ctx["policy"] == "DENY"
            and ctx["production_authorized"] is False, "archive scope")
    refs = index_references(ctx["evidence"])
    rows = ctx["verified_signals"]
    require(len(refs) == 4 and len(rows) == 4 and refs == index_references(rows), "exact four references")
    archive = read_archive([x["signal"] for x in rows],ctx["root"])
    require(deepcopy(read_context(run_id)) == (core,ctx), "archive changed during read")
    return {"run_id":run_id,"incident_id":run["incident_id"],
            "evidence":[refs[k] for k in sorted(refs)],**archive}


def review(read_context, run_id, analyst_provider, critic_provider, *, timeout_seconds=120):
    a,c = config(analyst_provider),config(critic_provider)
    require(a["model"] != c["model"] and a["endpoint"] != c["endpoint"]
            and type(timeout_seconds) is int and 1 <= timeout_seconds <= 120, "distinct bounded providers required")
    initial = proof(read_context,run_id)
    p = initial["projection"]
    aliases = {f"E{i+1:03d}":r["evidence_id"] for i,r in enumerate(initial["evidence"])}
    candidate = {"candidate_id":"C001","evidence_ids":sorted(aliases),
                 "incident_type":p["kind"],"measurement_classification":KINDS[p["kind"]],
                 "successful_probes":{k:count(p[k]) for k in ("baseline","fault","after")},
                 "probes_per_phase":5}
    wire = {"classification":"SYNTHETIC_ENTERPRISE_PROXY_ARCHIVE_ONLY","candidates":[candidate]}
    out = {"classification":"SYNTHETIC_ENTERPRISE_PROXY_MODEL_REVIEW","run_id":run_id,
           "incident_id":initial["incident_id"],"incident_type":p["kind"],
           "archive_sha256":digest(initial),"projection_sha256":initial["projection_sha256"],
           "component_verdict":initial["component_verdict"],"evidence":initial["evidence"],
           "state":"UNKNOWN","analyst":None,"critic":None,"invocations":[],
           "root_cause":"UNKNOWN","confidence":None,"causality_established":False,
           "model_independence_attested":False,"worker_action_verified":False,
           "fresh_post_action_observation":False,"learn_eligible":False,
           "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
    def finish():
        require(proof(read_context,run_id)==initial,"archive changed during review")
        return {**out,"review_sha256":digest(out)}
    selection = None
    for role,provider in (("ANALYST",a),("CRITIC",c)):
        require(proof(read_context,run_id)==initial,"archive changed before model invocation")
        payload = deepcopy(wire)
        if role=="CRITIC":
            payload["analyst_selection"]=deepcopy(selection)
        answer,receipt = call(role,provider,payload,timeout_seconds,domain="ENTERPRISE_PROXY_ARCHIVE_V1")
        if receipt["status"]=="RECEIVED":
            try:
                selection=_validate(answer,{"C001":candidate},role,"C001" if role=="CRITIC" else None)
            except AdvisoryRejection as exc:
                receipt.update(status="REJECTED",rejection_code=str(exc))
            else:
                receipt["status"]="VALIDATED"
        checked=validate_receipt(receipt)
        require(checked["role"]==role and checked["model"]==provider["model"]
                and checked["prompt_version"]=="E33_V1","model receipt identity")
        out["invocations"].append(checked)
        if checked["status"]!="VALIDATED":
            return finish()
        out[role.lower()]={**selection,"evidence_ids":sorted(aliases[e] for e in selection["evidence_ids"])}
        if selection["verdict"]=="ABSTAIN":
            return finish()
    out["state"]="OBSERVATION_SUPPORTED" if out["critic"]["verdict"]=="AGREE_CANDIDATE" else "DISPUTED"
    return finish()
