"""Read-only correlation of already materialized synthetic observations.

No private plan, expected scenario, severity label, predicted recovery,
action candidate, or measurement receipt is accepted by this consumer.
"""
import math
from datetime import datetime
from enterprise_context import TECH_ROOTS,digest

METRICS={
    "packet_loss":("percent","network",100),
    "capacity_used":("percent","storage",100),
    "auth_failure_rate":("percent","identity",100),
    "lock_wait_ms":("ms","database",1e6),
    "cpu_utilization":("percent","compute",100),
    "memory_utilization":("percent","compute",100),
    "io_wait_ms":("ms","storage",1e6),
    "connection_pool_used":("percent","database",100),
    "replication_lag_s":("seconds","database",1e6),
}
FIELDS={"resource","metric","unit","tick","occurred_at","value","classification","production_authorized"}
SOURCE="enterprise-parametric-observation"

def validate_metadata(value):
    if not isinstance(value,dict) or set(value)!={"classification","metric","unit","tick","value"}:
        raise ValueError("invalid modeled observation fields")
    metric=value["metric"]
    if not isinstance(metric,str) or metric not in METRICS:
        raise ValueError("unsupported modeled metric")
    unit,_,maximum=METRICS[metric]
    if (value["classification"]!="MODEL_GENERATED_OBSERVATION" or value["unit"]!=unit
        or type(value["tick"]) is not int or not 1<=value["tick"]<=120
        or type(value["value"]) not in (int,float) or not math.isfinite(value["value"])
        or not 0<=value["value"]<=maximum):
        raise ValueError("invalid modeled metric")
    return dict(value)

def correlate_observations(rows,graph,*,through_tick,lookback_ticks=4):
    from enterprise_correlation import preview
    from ingestion_demo import ingest
    if (type(through_tick) is not int or not 1<=through_tick<=120
        or type(lookback_ticks) is not int or not 1<=lookback_ticks<=8
        or not isinstance(rows,list) or len(rows)>1080):
        raise ValueError("invalid bounded observation window")
    selected=[];unsupported=[]
    for row in rows:
        if (not isinstance(row,dict) or set(row)!=FIELDS
            or row["classification"]!="MODEL_GENERATED_OBSERVATION"
            or row["production_authorized"] is not False
            or type(row["tick"]) is not int or not 1<=row["tick"]<=through_tick
            or not isinstance(row["resource"],str) or row["resource"] not in graph.nodes
            or not isinstance(row["metric"],str) or not isinstance(row["unit"],str)
            or type(row["value"]) not in (int,float) or not math.isfinite(row["value"])
            or row["value"]<0):
            raise ValueError("invalid or future observation")
        at=row["occurred_at"]
        if not isinstance(at,str) or datetime.strptime(at,"%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%dT%H:%M:%SZ")!=at:
            raise ValueError("invalid observation timestamp")
        if row["tick"]<max(1,through_tick-lookback_ticks+1):
            continue
        if row["metric"] not in METRICS or row["resource"] not in TECH_ROOTS:
            unsupported.append({"resource":row["resource"],"metric":row["metric"],"tick":row["tick"]})
            continue
        item=validate_metadata({k:row[k] for k in ("classification","metric","unit","tick","value")})
        if graph.nodes[row["resource"]]["type"]!=METRICS[item["metric"]][1]:
            raise ValueError("modeled observation asset type mismatch")
        selected.append({"id":"model-observation-"+digest(row)[:32],"kind":"metric","source":SOURCE,
            "resource":row["resource"],"tenant":"synthetic-demo","synthetic":True,"severity":"warning",
            "enterprise":{"asset_id":row["resource"],"occurred_at":at,"modeled_observation":item}})
    if len(selected)>100:raise ValueError("observation batch exceeds canonical ingestion bound")
    # Same ingestion and topology engine as historical correlation. No private
    # episode ID enters the event identity; identical samples deduplicate.
    result=preview(selected,graph,120,allow_modeled_observation=True) if selected else None
    signals=[]
    if selected:
        normalized=ingest(selected,allow_modeled_observation=True)
        for incident in normalized["incidents"]:
            for event in incident["evidence"]:
                signals.append({"resource":incident["resource"],**event})
        if result["unique"]!=len(signals):raise ValueError("correlation count mismatch")
    output={"classification":"SYNTHETIC_MODELED_OBSERVATION_CORRELATION",
        "through_tick":through_tick,"lookback_ticks":lookback_ticks,"received":len(selected),
        "unique":len(signals),"unsupported":sorted(unsupported,key=lambda x:(x["tick"],x["resource"],x["metric"])),
        "signals":signals,"correlation":result,"observed_outage_established":False,
        "causality_established":False,"incidents_created":False,"inference_performed":False,
        "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
    return {**output,"projection_sha256":digest(output)}
