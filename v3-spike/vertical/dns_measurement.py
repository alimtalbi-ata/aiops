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
