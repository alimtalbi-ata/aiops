"""Typed DNS probe evidence for the isolated LAB. Never an action capability."""
import math,re
from statistics import median
from datetime import datetime,timezone

ROOT="NODE-CI-ENT-DNS-PAR"
STATUSES={"NOERROR_EXPECTED_A","SERVFAIL","TIMEOUT","INVALID_RESPONSE"}

def validate(measurement):
    if type(measurement) is not dict or set(measurement)!={"classification","method","phase","target","window"}:
        raise ValueError("invalid DNS measurement")
    m=measurement
    if m["classification"]!="MEASURED_LOOPBACK_DNS_COMPONENT" or m["method"]!="UDP_FIXED_A_PROBE_5" or m["phase"] not in ("baseline","incident","recovery") or not isinstance(m["target"],str) or not re.fullmatch(r"[a-f0-9]{32}",m["target"]):
        raise ValueError("invalid DNS measurement identity")
    w=m["window"]
    if type(w) is not dict or set(w)!={"queries","successes","failures","failure_rate_pct","median_latency_ms","samples"} or type(w["samples"]) is not list or len(w["samples"])!=5:
        raise ValueError("invalid DNS window")
    for s in w["samples"]:
        if type(s) is not dict or set(s)!={"status","latency_ms"} or not isinstance(s["status"],str) or s["status"] not in STATUSES or type(s["latency_ms"]) not in (int,float) or not math.isfinite(s["latency_ms"]) or not 0<=s["latency_ms"]<=5000:
            raise ValueError("invalid DNS sample")
    ok=sum(s["status"]=="NOERROR_EXPECTED_A" for s in w["samples"])
    if any(type(w[k]) is not int for k in ("queries","successes","failures")) or w["queries"]!=5 or w["successes"]!=ok or w["failures"]!=5-ok or type(w["failure_rate_pct"]) not in (int,float) or w["failure_rate_pct"]!=20*(5-ok) or type(w["median_latency_ms"]) not in (int,float) or w["median_latency_ms"]!=median(s["latency_ms"] for s in w["samples"]):
        raise ValueError("DNS summary differs from samples")
    return m

def record(target,phase,window,at):
    m=validate({"classification":"MEASURED_LOOPBACK_DNS_COMPONENT","method":"UDP_FIXED_A_PROBE_5","target":target,"phase":phase,"window":window})
    return {"id":"dns-"+target+"-"+phase,"kind":"metric","source":"lab-dns-probe","resource":ROOT,
        "tenant":"synthetic-demo","synthetic":True,"severity":"critical" if window["failures"] else "warning",
        "enterprise":{"asset_id":ROOT,"occurred_at":at,"dns_measurement":m}}

def assess(rows):
    """Only trusted, independently re-read Evidence rows; no causal claim."""
    phases={};target=None;seen=set()
    for r in rows:
        sig=r["signal"];scope=sig["enterprise"];m=validate(scope["dns_measurement"])
        if scope["asset_id"]!=ROOT or sig["source"]!="metric:lab-dns-probe" or r["evidence_id"] in seen or m["phase"] in phases:
            raise ValueError("foreign or duplicate DNS evidence")
        if target is not None and m["target"]!=target:raise ValueError("mixed DNS targets")
        target=m["target"];seen.add(r["evidence_id"]);phases[m["phase"]]=(m,scope["occurred_at"],r["evidence_id"])
    if set(phases)!={"baseline","incident","recovery"}:raise ValueError("incomplete DNS comparison")
    b,i,a=(phases[k] for k in ("baseline","incident","recovery"))
    if not b[1]<i[1]<a[1] or b[0]["window"]["successes"]!=5 or i[0]["window"]["successes"]!=0:
        raise ValueError("unverified DNS incident")
    return {"classification":"MEASURED_DNS_COMPARISON","target":target,"state":"RECOVERED" if a[0]["window"]["successes"]==5 else "NOT_RECOVERED",
        "evidence_ids":[b[2],i[2],a[2]],"causality_established":False,"production_authorized":False,"operational_decision":"DENY"}

def compare_persisted(read_context, graph, *, original_run_id, comparison_run_id):
    """Read-only DNS component comparison; no action receipt or causal attribution."""
    from evidence_retrieval import index_references
    from enterprise_historical_correlation import reconstruct
    from enterprise_context import normalize,digest
    if (not all(isinstance(r,str) and re.fullmatch(r"RUN-[A-F0-9]{16}",r)
                for r in (original_run_id,comparison_run_id)) or original_run_id==comparison_run_id):
        raise ValueError("distinct selected DNS Runs required")
    sets=[];combined=[];phases={};incidents=[]
    for rid,expected in ((original_run_id,{"baseline","incident"}),(comparison_run_id,{"recovery"})):
        core,context=read_context(rid)
        run=core["run"];iid=run["incident_id"]
        if (core.get("production_authorized") is not False or run["run_id"]!=rid
            or run["mode"]!="DEMO" or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",iid)
            or context.get("classification")!="SYNTHETIC_LAB_CONTEXT"
            or context.get("run_id")!=rid or context.get("root")!=ROOT
            or context.get("production_authorized") is not False or context.get("policy")!="DENY"):
            raise ValueError("foreign DNS context")
        refs=index_references(context["evidence"]);rows=context["verified_signals"]
        if len(rows)!=len(expected) or index_references(rows)!=refs:
            raise ValueError("incomplete DNS Evidence set")
        local=set()
        for row in rows:
            sig=row["signal"]
            if sig["source"]!="metric:lab-dns-probe" or "observation" in sig:
                raise ValueError("foreign DNS signal")
            scope=normalize(sig["enterprise"],"metric")
            graph.validate_signal(ROOT,scope)
            measurement=validate(scope["dns_measurement"]);phase=measurement["phase"]
            if phase not in expected or phase in local or sig["event_id"]!="dns-"+measurement["target"]+"-"+phase:
                raise ValueError("invalid DNS phase binding")
            original=reconstruct(sig,ROOT)
            if original["tenant"]!="synthetic-demo" or original["synthetic"] is not True:
                raise ValueError("foreign DNS tenant")
            local.add(phase);phases[phase]=measurement
            combined.append(row)
        if local!=expected:raise ValueError("missing DNS phase")
        sets.append([refs[k] for k in sorted(refs)]);incidents.append(iid)
    if incidents[0]==incidents[1]:raise ValueError("distinct DNS incidents required")
    verdict=assess(combined)
    if any(s["status"]!="SERVFAIL" for s in phases["incident"]["window"]["samples"]):
        raise ValueError("SERVFAIL degradation not established")
    result={"classification":"SYNTHETIC_GAMMA_DNS_COMPONENT_READBACK",
            "original_run_id":original_run_id,"comparison_run_id":comparison_run_id,
            "original_incident_id":incidents[0],"comparison_incident_id":incidents[1],
            "original_evidence":sets[0],"comparison_evidence":sets[1],
            "target_id":verdict["target"],"state":verdict["state"],
            "windows":{p:phases[p]["window"] for p in ("baseline","incident","recovery")},
            "worker_execution_attested":False,"action_receipt_verified":False,
            "causality_established":False,"tenant_acl_qualified":False,
            "production_authorized":False,"operational_decision":"DENY"}
    return {**result,"comparison_sha256":digest(result)}
