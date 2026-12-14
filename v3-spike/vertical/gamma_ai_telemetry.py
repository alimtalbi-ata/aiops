"""E26 read-only local synthetic telemetry projection. No inference or mutation."""
from contextlib import closing
import json,re,sqlite3
from enterprise_context import digest
from ai_invocation_ledger import validate_record
from learned_decision_projection import validate_learned_projection

def snapshot(clock,run_ids):
    if (not isinstance(run_ids,list) or not 1<=len(run_ids)<=5 or any(not isinstance(x,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",x) for x in run_ids)
        or len(set(run_ids))!=len(run_ids)):raise ValueError("1–5 distinct synthetic run IDs required")
    # Use SQLite read-only URI: never create a ledger or modify the clock.
    with closing(sqlite3.connect(clock.path.as_uri()+"?mode=ro",uri=True,timeout=10)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_invocation_reviews'").fetchone()
        rows=db.execute("SELECT review_id,payload,payload_hash FROM ai_invocation_reviews ORDER BY review_id LIMIT 10001").fetchall() if exists else []
    if len(rows)>10000:raise ValueError("ledger exceeds bounded capacity")
    selected=[]
    for ident,raw,sha in rows:
        rec=json.loads(raw)
        if rec["review_id"]!=ident or digest(rec)!=sha:raise ValueError("corrupt ledger")
        validate_record(rec)
        # Entire review must be within explicitly requested run scope.
        if set(rec["run_ids"])<=set(run_ids):
            selected.append({"record":rec,"receipt_sha256":sha})
    if len(selected)>100:raise ValueError("too many scoped reviews")
    selected.sort(key=lambda r:(r["record"]["recorded_at"],r["record"]["review_id"]))
    calls=[c for r in selected for c in r["record"]["invocations"]]
    groups=[]
    import math
    for role,model,prompt in sorted({(x["role"],x["model"],x["prompt_version"]) for x in calls}):
        sub=[x for x in calls if (x["role"],x["model"],x["prompt_version"])==(role,model,prompt)]
        reported=[x for x in sub if x["usage_source"]=="provider_reported"]
        lat=sorted(x["latency_ms"] for x in sub)
        groups.append({"role":role,"model":model,"prompt_version":prompt,"invocations":len(sub),
            "validated":sum(x["status"]=="VALIDATED" for x in sub),"usage_reported_count":len(reported),
            "status_counts":{status:sum(x["status"]==status for x in sub) for status in ("VALIDATED","REJECTED","UNAVAILABLE_OR_INVALID")},
            "latency_p50_ms":lat[math.ceil(.5*len(lat))-1],"latency_p95_ms":lat[math.ceil(.95*len(lat))-1],
            **{k:sum(x[k] for x in reported) if len(reported)==len(sub) else None for k in ("prompt_tokens","completion_tokens","total_tokens")},
            "reported_partial_total_tokens":sum(x["total_tokens"] for x in reported) if reported else None,"cost":None,"ttft_ms":None})
    return {"classification":"SYNTHETIC_GAMMA_AI_TELEMETRY_E26","state":"AVAILABLE" if selected else "NO_RECEIPTS",
        "run_ids":sorted(run_ids),"review_count":len(selected),"invocation_count":len(calls),"groups":groups,
        "reviews":[{"review_id":r["record"]["review_id"],"run_ids":r["record"]["run_ids"],"state":r["record"]["state"],
          "recorded_at":r["record"]["recorded_at"],"context_sha256":r["record"]["context_sha256"],"receipt_sha256":r["receipt_sha256"]} for r in selected],
        "tenant_acl_qualified":False,"production_authorized":False,"operational_decision":"DENY"}


def bounded_metrics(clock,run_ids,profiles=()):
    """Scoped, bounded metric snapshot; not a global scrape or provider attestation.

    profiles is server-owned configuration: up to four exact model names, mapped
    to fixed slots. Unknown models share OTHER; no identity labels leave here.
    Counts are snapshot gauges, not monotonic process counters. Quantiles cannot
    be recombined from group quantiles and are intentionally not exported here.
    """
    if (not isinstance(profiles,(tuple,list)) or len(profiles)>4
            or any(not isinstance(p,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}",p) for p in profiles)
            or len(set(profiles))!=len(profiles)):
        raise ValueError("invalid bounded model profiles")
    source=snapshot(clock,run_ids)
    slots={name:"PROFILE_%d"%(i+1) for i,name in enumerate(profiles)}
    statuses=("VALIDATED","REJECTED","UNAVAILABLE_OR_INVALID")
    groups={}
    for group in source["groups"]:
        key=(group["role"],slots.get(group["model"],"OTHER"))
        item=groups.setdefault(key,{"role":key[0],"profile":key[1],"invocations":0,
            "status_counts":dict.fromkeys(statuses,0),"usage_reported_count":0,
            "reported_partial_total_tokens":None})
        item["invocations"]+=group["invocations"]
        for status in statuses:item["status_counts"][status]+=group["status_counts"][status]
        item["usage_reported_count"]+=group["usage_reported_count"]
        if group["reported_partial_total_tokens"] is not None:
            item["reported_partial_total_tokens"]=(item["reported_partial_total_tokens"] or 0)+group["reported_partial_total_tokens"]
    for item in groups.values():
        item["usage_unavailable_count"]=item["invocations"]-item["usage_reported_count"]
        item["total_tokens"]=item["reported_partial_total_tokens"] if not item["usage_unavailable_count"] else None
    return {"classification":"SYNTHETIC_GAMMA_AI_BOUNDED_METRICS","state":source["state"],
        "review_count":source["review_count"],"invocation_count":source["invocation_count"],
        "metric_kind":"SCOPED_SNAPSHOT_GAUGES","model_execution_attested":False,
        "groups":[groups[k] for k in sorted(groups)],"production_authorized":False,"operational_decision":"DENY"}


def decision_snapshot(clock,review_id,run_ids):
    """Exact-scope read of durable advisory; never creates tables or runs inference."""
    if (not isinstance(review_id,str) or not re.fullmatch(r"AI-[a-f0-9]{32}",review_id)
            or not isinstance(run_ids,list) or not 2<=len(run_ids)<=5
            or any(not isinstance(x,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",x) for x in run_ids)
            or len(set(run_ids))!=len(run_ids)):
        raise ValueError("invalid review scope")
    ids=sorted(run_ids)
    with closing(sqlite3.connect(clock.path.as_uri()+"?mode=ro",uri=True,timeout=10)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('ai_invocation_reviews','ai_decision_handoffs')")}
        if tables!={"ai_invocation_reviews","ai_decision_handoffs"}:
            raise ValueError("decision unavailable")
        row=db.execute("SELECT r.payload,r.payload_hash,d.payload,d.payload_hash FROM ai_invocation_reviews r JOIN ai_decision_handoffs d ON d.review_id=r.review_id WHERE r.review_id=?",(review_id,)).fetchone()
    if row is None:raise ValueError("decision unavailable")
    record,decision=json.loads(row[0]),json.loads(row[2])
    validate_record(record)
    if (digest(record)!=row[1] or digest(decision)!=row[3] or record["review_id"]!=review_id
            or record["run_ids"]!=ids or decision.get("classification")!="SYNTHETIC_AI_DECISION_HANDOFF"
            or decision.get("review_id")!=review_id or decision.get("receipt_sha256")!=row[1]
            or decision.get("run_ids")!=ids or decision.get("context_sha256")!=record["context_sha256"]
            or decision.get("state")!=record["state"] or decision.get("action_authorized") is not False
            or decision.get("production_authorized") is not False or decision.get("operational_decision")!="DENY"):
        raise ValueError("unverified decision or scope")
    validate_learned_projection(decision)
    return {"classification":"SYNTHETIC_GAMMA_AI_DECISION_READBACK","review_id":review_id,
            "run_ids":ids,"decision":decision,"decision_sha256":row[3],
            "receipt_sha256":row[1],"inference_performed":False,"tenant_acl_qualified":False,
            "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}


def bind_incident(snapshot, selected, load):
    """Join a verified ledger decision to fresh server reads in the single synthetic LAB."""
    runs = snapshot["run_ids"]
    decision = snapshot["decision"]
    if (selected not in runs or not 1 <= len(runs) <= 5 or len(set(runs)) != len(runs)
            or decision["run_ids"] != runs or snapshot["operational_decision"] != "DENY"
            or snapshot["action_authorized"] is not False):
        raise ValueError("unbound selection")
    def check_scope(obj):
        if not isinstance(obj, dict) or any(obj[k] != "synthetic-demo" for k in ("tenant", "tenant_id") if k in obj):
            raise ValueError("foreign LAB scope")
    for item in [snapshot, decision, *decision.get("learned_references", [])]:
        check_scope(item)
    contexts = {}
    evidence = {}
    for rid in runs:
        result = load(rid)
        check_scope(result)
        if (result["classification"] != "SYNTHETIC_ENTERPRISE_CONTEXT_E1"
                or result["tenant"] != "synthetic-demo" or result["run_id"] != rid
                or result["production_authorized"] is not False or result["tenant_acl_qualified"] is not False
                or result["operational_decision"] != "DENY" or not result["root"]
                or not result["incident_id"] or not 1 <= len(result["timeline"]) <= 20):
            raise ValueError("invalid server context")
        contexts[rid] = result
        for row in result["timeline"]:
            check_scope(row)
            eid = row["evidence_id"]
            if (eid in evidence or row["resource"] != result["root"]
                    or row.get("run_id", rid) != rid
                    or row.get("incident_id", result["incident_id"]) != result["incident_id"]
                    or not re.fullmatch("[0-9a-f]{64}", row["payload_hash"])):
                raise ValueError("ambiguous evidence")
            evidence[eid] = (rid, result["incident_id"], row["payload_hash"])
    cited = set()
    for ref in decision["observed_evidence"]:
        check_scope(ref)
        eid = ref["evidence_id"]
        if eid in cited or evidence.get(eid) != (ref["run_id"], ref["incident_id"], ref["payload_hash"]):
            raise ValueError("foreign citation")
        cited.add(eid)
    context = contexts[selected]
    return dict(snapshot, proof_scope=dict(tenant=context["tenant"], run_id=selected,
                incident_id=context["incident_id"], target=context["root"],
                verified_ids=sorted(e for e in cited if evidence[e][0] == selected),
                tenant_acl_qualified=False, operational_decision="DENY"))
