"""Candidate: project verified, timestamped LAB latency Evidence into observations.

Call only under the existing locked synthetic ingestion gate transaction.
No timestamps, thresholds, changes or tenant authorization are inferred.
"""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import math
import re
from statistics import median


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def project(rid, iid, evidence):
    rows = []
    for eid, origin, provenance, doc, digest in evidence:
        signal = doc["signal"]
        scope = signal.get("enterprise")
        if not isinstance(scope, dict) or "measurement" not in scope:
            continue
        m, obs = scope["measurement"], signal.get("observation")
        if (origin != "v3-synthetic-ingestion" or provenance.get("synthetic") is not True
                or provenance.get("run_id") != rid or doc.get("run_id") != rid or doc.get("incident_id") != iid
                or hashlib.sha256(canonical(doc).encode()).hexdigest() != digest
                or not re.fullmatch(r"EVD-[A-F0-9]{16}", eid)
                or not isinstance(signal.get("source"), str) or not signal["source"].startswith("metric:")
                or not isinstance(signal.get("event_id"), str)
                or not isinstance(scope.get("asset_id"), str)
                or not re.fullmatch(r"NODE-CI-ENT-[A-Z0-9-]{1,80}", scope["asset_id"])
                or not isinstance(doc.get("resource"), str) or not re.fullmatch(r"NODE-CI-[A-Z0-9-]{1,80}", doc["resource"])
                or not isinstance(scope.get("occurred_at"), str)
                or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", scope["occurred_at"])
                or type(m) is not dict or set(m) != {"classification", "method", "samples_ms"}
                or m["classification"] != "MEASURED_SYNTHETIC_LAB" or m["method"] != "HTTP_MONOTONIC_MEDIAN_5"
                or type(m["samples_ms"]) is not list or len(m["samples_ms"]) != 5
                or any(type(v) not in (int,float) or not math.isfinite(v) or not 0 < v <= 1e9 for v in m["samples_ms"])
                or type(obs) is not dict or set(obs) != {"metric","phase","value"}
                or obs["metric"] != "latency_ms" or obs["phase"] not in ("baseline","incident","recovery")
                or type(obs["value"]) not in (int,float) or not math.isfinite(obs["value"]) or not 0 < obs["value"] <= 1e9
                or obs["value"] != round(median(m["samples_ms"]),3)):
            raise ValueError("unverified measured observation")
        at = datetime.strptime(scope["occurred_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        oid = "OBS-" + hashlib.sha256(("V3-LAB-OBS:" + eid).encode()).hexdigest()[:32]
        payload = {"classification":"V3_MEASURED_LAB_OBSERVATION","run_id":rid,"incident_id":iid,
                   "tenant_scope":"synthetic-demo","evidence_sha256":digest,"resource":doc["resource"],
                   "event_id":signal["event_id"],"phase":obs["phase"],"enterprise":scope,
                   "production_authorized":False}
        rows.append((oid,scope["asset_id"],"latency_ms",Decimal(str(obs["value"])),"ms",at,"UNKNOWN",eid,payload))
    if len({r[7] for r in rows}) != len(rows):
        raise ValueError("duplicate observation evidence")
    return sorted(rows,key=lambda r:r[0])


def persist(connection, rows, *, replay):
    """No commit here. New gate creates observations; exact replay only reads."""
    for row in rows:
        oid,node,metric,value,unit,at,status,eid,payload = row
        if not connection.execute("select 1 from aiops.twin_nodes where node_id=%s",(node,)).fetchone():
            raise ValueError("unknown observation asset")
        existing = connection.execute(
            "select observation_id,node_id,metric,value,unit,observed_at,status,evidence_id,payload "
            "from aiops.observations where observation_id=%s or evidence_id=%s limit 2",(oid,eid)).fetchall()
        if replay:
            if (len(existing)!=1 or tuple(existing[0][:8]) != row[:8]
                    or canonical(existing[0][8]) != canonical(payload)):
                raise ValueError("observation replay mismatch or migration required")
        elif existing:
            raise ValueError("orphan observation")
        else:
            connection.execute(
                "insert into aiops.observations(observation_id,node_id,metric,value,unit,observed_at,status,evidence_id,payload) "
                "values(%s,%s,%s,%s,%s,%s,%s,%s,%s)",(*row[:8],canonical(payload)))
