"""Read-only NovaShop context on a canonical DEMO Run, never an action adapter."""
import hashlib
import json
from datetime import datetime, timezone

from bounded_http_transport import get_ingestion_evidence
from core_ingest import read_ingestion_evidence
from core_read import read_run
from ingestion_demo import ingest
from lab_context import get
from novashop_lab import SCENARIOS, records, topology_impact, verify_topology


def decode_signal(signal):
    """Reconstruct the archived observation, not a fresh/actionable measurement."""
    if type(signal) is not dict or signal.get("source") != "event:novashop-prometheus-lab":
        raise ValueError("foreign NovaShop signal")
    scope=signal.get("enterprise")
    if type(scope) is not dict or set(scope)!={"asset_id","message","occurred_at"}:
        raise ValueError("invalid NovaShop signal scope")
    message=json.loads(scope["message"])
    if type(message) is not dict or set(message)!={"scenario_id","value","unit","threshold","comparison","oldest_sample_at"}:
        raise ValueError("invalid NovaShop observation message")
    scenario=message["scenario_id"]
    if scenario not in SCENARIOS:
        raise ValueError("unknown NovaShop scenario")
    family,target,*_=SCENARIOS[scenario]
    observed=int(datetime.strptime(scope["occurred_at"],"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())
    snapshot={**message,"observed_at":observed,"incident_type":family,
              "resource":"novashop-"+target,"triggered":True,
              "classification":"PROMETHEUS_LAB_OBSERVATION","production_authorized":False}
    batch=records(snapshot)
    incident=ingest(batch)["incidents"][0]
    if incident["evidence"]!=[signal]:
        raise ValueError("normalized signal identity or observation mismatch")
    link=topology_impact(scenario)
    if scope["asset_id"]!=link["evidence_asset_id"] or incident["resource"]!=link["resource"]:
        raise ValueError("foreign Twin mapping")
    return snapshot,incident,link


def read_context(core_port,token,run_id,twin_port,evidence_port):
    return read_context_with(run_id,
        lambda rid:read_run(core_port,token,rid,include_ingestion_scenario=True),
        lambda rid:get_ingestion_evidence(evidence_port,rid),
        lambda path:get(twin_port,path))


def read_context_with(run_id,read_core,read_evidence,read_twin):
    """Only trusted fixed-destination readers; identical canonical projection."""
    core=read_core(run_id)
    run=core["run"]
    if run["run_id"]!=run_id: raise ValueError("foreign NovaShop run")
    rows=read_evidence(run_id)["items"]
    if type(rows) is not list or len(rows)!=1:
        raise ValueError("single NovaShop observation required")
    row=rows[0]
    snapshot,incident,link=decode_signal(row["payload"]["signal"])
    digest=hashlib.sha256(json.dumps(incident,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    if run["incident_id"]!="INC-CI-INGEST-"+digest[:32]:
        raise ValueError("foreign incident binding")
    refs=[{k:row[k] for k in ("evidence_id","payload_hash")}]
    verified=read_ingestion_evidence(None,run,incident,refs,reader=read_evidence)
    graph=verify_topology(read_twin("/api/twin/graph"))
    impact=read_twin("/api/twin/impact/"+link["twin_root"])
    expected={link["twin_root"]:0,**{n["node_id"]:1 for n in link["potential_capabilities"]}}
    actual={n["node_id"]:n["depth"] for n in impact["affected"]}
    if impact["root"]!=link["twin_root"] or len(actual)!=len(impact["affected"]) or actual!=expected:
        raise ValueError("unverified modeled impact")
    return {"classification":"NOVASHOP_READONLY_RUN_CONTEXT","core":core,
            "historical_observation":snapshot,"observation_freshness_attested":False,
            "evidence":verified,"topology":graph,"potential_impact":link,
            "rca":"UNKNOWN","operational_decision":"DENY","action_authorized":False,
            "production_authorized":False,"action_executed_by_reader":False}
