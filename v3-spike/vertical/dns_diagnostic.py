"""DNS pre-action hypothesis from independently read LAB observations.
This is a deterministic diagnostic input for a future model review, not RCA,
Policy admission, or a command. Unknown/mixed replies do not permit a plan.
"""
from datetime import datetime
import re
from enterprise_context import digest,normalize
from dns_measurement import ROOT,validate
from evidence_retrieval import index_references

def require(ok,message):
    if not ok:raise ValueError(message)

def diagnose(core,context,graph):
    run=core["run"];rid=run["run_id"];iid=run["incident_id"]
    require(core["production_authorized"] is False and run["mode"]=="DEMO" and run["status"]=="CREATED"
        and re.fullmatch(r"RUN-[A-F0-9]{16}",rid) and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",iid)
        and context["classification"]=="SYNTHETIC_LAB_CONTEXT" and context["run_id"]==rid
        and context["root"]==ROOT and context["production_authorized"] is False and context["policy"]=="DENY",
        "foreign DNS run")
    refs=index_references(context["evidence"]);rows=context["verified_signals"]
    require(index_references(rows)==refs and len(rows)<=2,"invalid DNS evidence set")
    phases={};target=None
    for row in rows:
        sig=row["signal"]
        require(sig["source"]=="metric:lab-dns-probe" and "observation" not in sig,"foreign DNS signal")
        scope=normalize(sig["enterprise"],"metric")
        graph.validate_signal(ROOT,scope)
        m=validate(scope["dns_measurement"]);phase=m["phase"]
        require(phase in ("baseline","incident") and phase not in phases and
            sig["event_id"]=="dns-"+m["target"]+"-"+phase,"invalid phase identity")
        require(target is None or target==m["target"],"mixed fixture incarnations")
        target=m["target"];phases[phase]=(m,scope["occurred_at"],refs[row["evidence_id"]])
    apps=sorted(graph.scope(ROOT)["applications"])
    topology=digest({"nodes":sorted(graph.nodes.values(),key=lambda n:n["node_id"]),"edges":sorted(graph.edges)})
    result={"classification":"SYNTHETIC_DNS_DIAGNOSTIC_INPUT","run_id":rid,"incident_id":iid,
        "asset_id":ROOT,"target":target,"topology_sha256":topology,"potential_applications":apps,
        "state":"UNKNOWN","reason":"INSUFFICIENT_PHASES","candidate":None,
        "evidence":[refs[k] for k in sorted(refs)],"root_cause":"UNKNOWN","confidence":None,
        "causality_established":False,"observed_outage_established":False,"llm_inference_performed":False,
        "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
    if set(phases)=={"baseline","incident"}:
        b,bt,br=phases["baseline"];i,it,ir=phases["incident"]
        delta=(datetime.strptime(it,"%Y-%m-%dT%H:%M:%SZ")-datetime.strptime(bt,"%Y-%m-%dT%H:%M:%SZ")).total_seconds()
        if not 0<delta<=120:result["reason"]="UNVERIFIED_TEMPORAL_ORDER"
        elif b["window"]["successes"]!=5:result["reason"]="NOMINAL_BASELINE_NOT_ESTABLISHED"
        elif all(s["status"]=="SERVFAIL" for s in i["window"]["samples"]):
            candidate={"hypothesis":"DNS_RESOLUTION_SERVFAIL_OBSERVED","resolution_candidate":"RESET_LAB_DNS_FIXTURE",
                "implementation_status":"CONTROLLER_FIXTURE_ONLY","asset_id":ROOT,"target":target,
                "baseline_failure_rate_pct":b["window"]["failure_rate_pct"],"incident_failure_rate_pct":i["window"]["failure_rate_pct"],
                "baseline_median_ms":b["window"]["median_latency_ms"],"incident_median_ms":i["window"]["median_latency_ms"],
                "evidence":[br,ir],"required_verify":"FIVE_FRESH_EXPECTED_A_RESPONSES",
                "action_authorized":False}
            result.update(state="CANDIDATE_ONLY",reason="FIVE_SERVFAIL_AFTER_NOMINAL",candidate=candidate)
        else:result["reason"]="OTHER_OR_MIXED_DNS_RESPONSES"
    return {**result,"diagnostic_sha256":digest(result)}
