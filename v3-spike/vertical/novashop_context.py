"""Read-only mapping of an exact persisted NovaShop Prometheus event to its Twin."""
from datetime import datetime, timezone
import hashlib
import json

from ingestion_demo import ingest
from novashop_lab import SCENARIOS, records, topology_impact, verify_topology


def bind(items, graph):
    if len(items) != 1:
        raise ValueError("one NovaShop observation required")
    payload = items[0]["payload"]
    signal = payload["signal"]
    scope = signal["enterprise"]
    message = json.loads(scope["message"])
    if set(message) != {"scenario_id", "value", "unit", "threshold", "comparison", "oldest_sample_at"}:
        raise ValueError("foreign observation")
    scenario = message["scenario_id"]
    if scenario not in SCENARIOS:
        raise ValueError("unknown NovaShop scenario")
    link = topology_impact(scenario)
    observed_at = int(datetime.strptime(scope["occurred_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())
    observation = {**message, "incident_type": link["incident_type"], "resource": link["resource"],
                   "observed_at": observed_at, "triggered": True,
                   "classification": "PROMETHEUS_LAB_OBSERVATION", "production_authorized": False}
    incident, = ingest(records(observation))["incidents"]
    digest=hashlib.sha256(json.dumps(incident,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    if (payload["incident_id"]!="INC-CI-INGEST-"+digest[:32]
            or signal != incident["evidence"][0] or payload["resource"] != link["resource"]
            or payload["correlation_id"] != incident["id"]):
        raise ValueError("NovaShop signal binding mismatch")
    verify_topology(graph)
    return link, observation


def verify_impact(link, affected):
    expected = {link["twin_root"]: 0, **{n["node_id"]: 1 for n in link["potential_capabilities"]}}
    actual = {n["node_id"]: n["depth"] for n in affected}
    if len(actual) != len(affected) or actual != expected:
        raise ValueError("NovaShop impact mismatch")
