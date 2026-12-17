"""Read-only proof of observations bound to the measured multiasset receipt."""
import hashlib
import json
import re
from datetime import datetime
from statistics import median


def require(ok):
    if not ok:
        raise ValueError("measured observation restore mismatch")


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)


def verify(query, measured):
    require(measured.get("classification")=="MULTIASSET_MEASURED_SYNTHETIC_LAB"
            and measured.get("result")=="PASS" and measured.get("production_authorized") is False)
    episodes=measured["incidents"]
    require(type(episodes) is list and len(episodes)==2)
    result=[]
    seen=set()
    for ep in episodes:
        rid,iid=ep["run_id"],ep["incident_id"]
        refs=ep["evidence_sha256"]
        require(isinstance(rid,str) and re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
                and isinstance(iid,str) and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",iid)
                and rid not in seen and type(refs) is dict and len(refs)==4
                and all(re.fullmatch(r"EVD-[A-F0-9]{16}",e) and re.fullmatch(r"[a-f0-9]{64}",h) for e,h in refs.items()))
        seen.add(rid)
        ids=",".join("'"+eid+"'" for eid in sorted(refs))
        rows=json.loads(query(
            "SELECT coalesce(jsonb_agg(jsonb_build_object('observation',to_jsonb(o),"
            "'evidence',to_jsonb(e)) ORDER BY o.observation_id),'[]')::text "
            "FROM aiops.observations o LEFT JOIN aiops.evidence e ON e.evidence_id=o.evidence_id "
            "WHERE o.payload->>'run_id'='"+rid+"' OR o.evidence_id IN ("+ids+");"))
        require(type(rows) is list and len(rows)==2)
        phases={}
        for row in rows:
            o,e=row["observation"],row["evidence"]
            eid=o["evidence_id"]
            doc=e["payload"]
            sig=doc["signal"]
            scope=sig["enterprise"]
            sample=sig["observation"]
            payload=o["payload"]
            phase=sample["phase"]
            require(phase in ("baseline","incident") and phase not in phases
                    and eid in refs and e["evidence_id"]==eid
                    and e["source"]=="v3-synthetic-ingestion"
                    and e["provenance"]["synthetic"] is True and e["provenance"]["run_id"]==rid
                    and e["payload_hash"]==refs[eid]==hashlib.sha256(canonical(doc).encode()).hexdigest()
                    and doc["run_id"]==rid and doc["incident_id"]==iid and doc["resource"]==ep["resource"]
                    and sig["source"].startswith("metric:")
                    and scope.get("application_id")==ep["application"]
                    and scope["measurement"]["classification"]=="MEASURED_SYNTHETIC_LAB"
                    and scope["measurement"]["method"]=="HTTP_MONOTONIC_MEDIAN_5"
                    and len(scope["measurement"]["samples_ms"])==5
                    and sample["value"]==round(median(scope["measurement"]["samples_ms"]),3)==ep[phase+"_ms"]==o["value"]
                    and sample["metric"]==o["metric"]=="latency_ms" and o["unit"]=="ms"
                    and o["status"]=="UNKNOWN" and o["node_id"]==scope["asset_id"]
                    and datetime.fromisoformat(o["observed_at"])==datetime.fromisoformat(scope["occurred_at"].replace("Z","+00:00"))
                    and o["observation_id"]=="OBS-"+hashlib.sha256(("V3-LAB-OBS:"+eid).encode()).hexdigest()[:32]
                    and payload=={"classification":"V3_MEASURED_LAB_OBSERVATION","run_id":rid,
                      "incident_id":iid,"tenant_scope":"synthetic-demo","evidence_sha256":refs[eid],
                      "resource":ep["resource"],"event_id":sig["event_id"],"phase":phase,
                      "enterprise":scope,"production_authorized":False})
            phases[phase]=eid
        require(set(phases)=={"baseline","incident"} and set(phases.values())==set(ep["rca_evidence_ids"]))
        result.append({"run_id":rid,"incident_id":iid,"observation_evidence":phases,
                       "rows_sha256":hashlib.sha256(canonical(rows).encode()).hexdigest()})
    return {"result":"PASS","runs":result,"observations":4,"production_authorized":False}
