"""Read-only correlation of already materialized synthetic observations.

No private plan, expected scenario, severity label, predicted recovery,
action candidate, or measurement receipt is accepted by this consumer.
"""
import math
from datetime import datetime
from enterprise_context import TECH_ROOTS,DATACENTER_ROOTS,EXPANDED_ROOTS,digest
OBSERVATION_ROOTS=TECH_ROOTS|DATACENTER_ROOTS|EXPANDED_ROOTS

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
    "host_health":("binary","esxi_host",1),
    "service_health":("binary","nova_compute",1),
    "probe_loss_pct":("percent","virtual_network",100),
    "active_paths":("count","san_path",1024),
    "quota_free_bytes":("bytes","nas_share",2**60),
    "usable_bytes":("bytes","object_pool",2**60),
    "active_connections":("count","load_balancer",10**9),
    "session_utilization_pct":("percent","firewall",100),
    "unschedulable_pods":("count","container_platform",10**6),
    "restart_count_delta":("count","container",10**6),
    "pull_error_rate":("percent","registry",100),
    "dns_failure_rate":("percent","dns",100),
    "healthy_backends":("count","load_balancer",10**6),
    "blocked_request_rate":("percent","firewall",100),
    "remaining_validity_days":("days","certificate",36500),
    "eviction_rate":("count_per_minute","cache",10**9),
    "consumer_lag":("messages","message_broker",10**9),
    "failed_backup_jobs":("count","backup",10**6),
    "request_error_rate":("percent","object_storage",100),
    "tunnel_availability":("percent","vpn",100),
    "connection_failure_rate":("percent","cache",100),
    "active_consumers":("count","message_broker",10**6),
    "resolution_latency_ms":("ms","dns",10**6),
}
# Public technical contracts only. Limits are illustrative LAB thresholds.
# Unit, allowed types, maximum, alert threshold, low-is-alert.
FULL_METRICS = {
    "battery_health": ("percent", ("ups",), 100, 40, True),
    "input_power_available": ("binary", ("ups",), 1, 0, True),
    "outlet_power_watts": ("watts", ("pdu",), 1e6, 0, True),
    "healthy_power_supplies": ("count", ("power_supply",), 64, 1, True),
    "site_power_available": ("binary", ("site_power",), 1, 0, True),
    "rack_temperature_celsius": ("celsius", ("cooling",), 150, 35, False),
    "io_latency_ms": ("ms", ("san_volume",), 1e6, 50, False),
    "free_bytes": ("bytes", ("san_volume",), 2**60, 0, True),
    "health_status": ("binary", ("san_controller",), 1, 0, True),
    "replication_lag_seconds": ("seconds", ("san_volume", "object_bucket"), 1e7, 300, False),
    "fc_link_errors": ("count", ("san_fabric",), 2**32, 1, False),
    "client_probe_ok": ("binary", ("nas_share",), 1, 0, True),
    "node_health": ("binary", ("nas_node",), 1, 0, True),
    "protocol_latency_ms": ("ms", ("nas_share",), 1e6, 100, False),
    "snapshot_job_state": ("binary", ("nas_volume",), 1, 0, True),
    "http_5xx_rate": ("percent", ("object_endpoint",), 100, 10, False),
    "replica_health": ("binary", ("object_pool",), 1, 0, True),
    "http_403_rate": ("percent", ("object_endpoint",), 100, 10, False),
}
METRICS.update({k: (u, types[0], maximum) for k,(u,types,maximum,_,_) in FULL_METRICS.items()})

# A metric can have more than one explicit asset type, never arbitrary types.
def metric_asset_compatible(metric,asset_type):
    if metric in FULL_METRICS:
        return asset_type in FULL_METRICS[metric][1]
    return asset_type==METRICS[metric][1] or (metric=="memory_utilization" and asset_type=="container")

EXPANDED_METRICS=frozenset(("unschedulable_pods","restart_count_delta","pull_error_rate","dns_failure_rate",
    "healthy_backends","blocked_request_rate","remaining_validity_days","eviction_rate","consumer_lag",
    "failed_backup_jobs","request_error_rate","tunnel_availability","connection_failure_rate",
    "active_consumers","resolution_latency_ms"))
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
    if unit in ("binary","count","bytes","messages") and type(value["value"]) is not int:
        raise ValueError("integer modeled metric required")
    return dict(value)

# Illustrative review thresholds, not calibrated SLOs or scenario truth.
# A threshold crossing is only a single-source modeled alert.
REVIEW_PROFILE="MODELED_METRIC_REVIEW_V2"
REVIEW_LIMITS={
    "packet_loss":5, "capacity_used":90, "auth_failure_rate":10,
    "lock_wait_ms":500, "cpu_utilization":90, "memory_utilization":90,
    "io_wait_ms":100, "connection_pool_used":90, "replication_lag_s":60,
    "host_health":0, "service_health":0, "probe_loss_pct":5,
    "active_paths":1, "quota_free_bytes":0, "usable_bytes":0,
    "active_connections":5000, "session_utilization_pct":90,
    "unschedulable_pods":1,"restart_count_delta":5,"pull_error_rate":10,"dns_failure_rate":10,
    "healthy_backends":1,"blocked_request_rate":25,"remaining_validity_days":7,"eviction_rate":100,
    "consumer_lag":1000,"failed_backup_jobs":1,"request_error_rate":10,"tunnel_availability":50,
    "connection_failure_rate":10,"active_consumers":1,"resolution_latency_ms":100,
}
LOW_IS_ALERT=frozenset(("host_health","service_health","active_paths","quota_free_bytes","usable_bytes",
    "healthy_backends","remaining_validity_days","tunnel_availability","active_consumers"))

REVIEW_LIMITS.update({k: spec[3] for k, spec in FULL_METRICS.items()})
LOW_IS_ALERT |= frozenset(k for k, spec in FULL_METRICS.items() if spec[4])
EXPANDED_METRICS |= frozenset(FULL_METRICS)

def review_window(signals,through_tick):
    from collections import Counter,defaultdict
    buckets=defaultdict(list)
    for signal in signals:
        item=signal["enterprise"]["modeled_observation"]
        buckets[(signal["resource"],item["metric"])].append(signal)
    assessments=[]
    active=set()
    for (resource,metric),samples in sorted(buckets.items()):
        latest=max(s["enterprise"]["modeled_observation"]["tick"] for s in samples)
        recent=[s for s in samples if s["enterprise"]["modeled_observation"]["tick"]==latest]
        recent.sort(key=lambda s:s["event_id"])
        values=[s["enterprise"]["modeled_observation"]["value"] for s in recent]
        threshold=REVIEW_LIMITS[metric]
        if latest!=through_tick:
            state="NO_CURRENT_SAMPLE"
        elif len(set(values))!=1:
            state="CONFLICTING_SAMPLES"
        elif (values[0]<=threshold if metric in LOW_IS_ALERT else values[0]>=threshold):
            state="UNCORROBORATED_ALERT"
            active.update(s["event_id"] for s in recent)
        else:
            state="WITHIN_REVIEW_RANGE" if metric in LOW_IS_ALERT else "BELOW_REVIEW_THRESHOLD"
        assessments.append({"resource":resource,"metric":metric,"unit":METRICS[metric][0],
            "domain":("object_bucket" if metric=="replication_lag_seconds" and resource.endswith("-OBJBUCKET-LYO") else "container" if metric=="memory_utilization" and resource.endswith("-POD-PAY") else METRICS[metric][1]),"latest_tick":latest,
            ("threshold_lte" if metric in LOW_IS_ALERT else "threshold_gte"):threshold,
            "disposition":state,"sample_values":sorted(set(values)),
            "signal_refs":[{"event_id":s["event_id"],"sha256":s["sha256"]} for s in recent],
            "root_cause":"UNKNOWN","independent_sources_verified":False})
    counts=Counter(a["disposition"] for a in assessments)
    expanded=any(a["metric"] in EXPANDED_METRICS or a["domain"]=="container" for a in assessments)
    return {"classification":"SYNTHETIC_THRESHOLD_REVIEW","profile":"MODELED_METRIC_REVIEW_V3" if expanded else REVIEW_PROFILE,
        "thresholds_calibrated":False,"through_tick":through_tick,
        "assessments":assessments,"series_count":len(assessments),
        "counts":{k:counts[k] for k in ("UNCORROBORATED_ALERT","BELOW_REVIEW_THRESHOLD",
            "CONFLICTING_SAMPLES","NO_CURRENT_SAMPLE","WITHIN_REVIEW_RANGE")},
        "root_cause":"UNKNOWN","observed_outage_established":False,
        "observed_recovery_established":False,"independent_sources_verified":False,
        "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"},active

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
        if row["metric"] not in METRICS or row["resource"] not in OBSERVATION_ROOTS:
            unsupported.append({"resource":row["resource"],"metric":row["metric"],"tick":row["tick"]})
            continue
        item=validate_metadata({k:row[k] for k in ("classification","metric","unit","tick","value")})
        if not metric_asset_compatible(item["metric"],graph.nodes[row["resource"]]["type"]):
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
    review,active=review_window(signals,through_tick)
    # The anomaly-only projection excludes stale, conflicting and below-threshold series.
    active_rows={row["id"]:row for row in selected if row["id"] in active}
    alert_records=[active_rows[key] for key in sorted(active_rows)]
    alert_correlation=preview(alert_records,graph,120,allow_modeled_observation=True) if alert_records else None
    review["alert_correlation"]=alert_correlation
    output={"classification":"SYNTHETIC_MODELED_OBSERVATION_CORRELATION",
        "through_tick":through_tick,"lookback_ticks":lookback_ticks,"received":len(selected),
        "unique":len(signals),"unsupported":sorted(unsupported,key=lambda x:(x["tick"],x["resource"],x["metric"])),
        "signals":signals,"correlation":result,"detection_review":review,"observed_outage_established":False,
        "causality_established":False,"incidents_created":False,"inference_performed":False,
        "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
    return {**output,"projection_sha256":digest(output)}


def modeled_review_context(projection):
    """Reconstruct the exact bounded wire context without model calls."""
    if (projection.get("classification")!="SYNTHETIC_MODELED_OBSERVATION_CORRELATION"
        or projection.get("production_authorized") is not False
        or projection.get("action_authorized") is not False
        or projection.get("incidents_created") is not False
        or projection.get("operational_decision")!="DENY"
        or projection.get("projection_sha256")!=digest({k:v for k,v in projection.items() if k!="projection_sha256"})):
        raise ValueError("invalid modeled projection")
    review,active=review_window(projection["signals"],projection["through_tick"])
    reported=projection["detection_review"]
    if review!={k:v for k,v in reported.items() if k!="alert_correlation"}:
        raise ValueError("inconsistent modeled threshold review")
    signals={s["event_id"]:s for s in projection["signals"]}
    if len(signals)!=len(projection["signals"]):raise ValueError("ambiguous observation")
    candidates={}
    alias_map={}
    for assessment in review["assessments"]:
        if assessment["disposition"]!="UNCORROBORATED_ALERT":continue
        refs=assessment["signal_refs"]
        aliases=[]
        for ref in refs:
            signal=signals[ref["event_id"]]
            if ref["event_id"] not in active or signal["sha256"]!=ref["sha256"]:
                raise ValueError("unbound modeled observation")
            alias="O%03d"%(len(alias_map)+1)
            alias_map[alias]=ref
            aliases.append(alias)
        cid="C%03d"%(len(candidates)+1)
        candidates[cid]={"candidate_id":cid,"evidence_ids":sorted(aliases),
            "resource":assessment["resource"],"metric":assessment["metric"],"unit":assessment["unit"],
            "sample_values":assessment["sample_values"],
            "threshold":assessment.get("threshold_lte",assessment.get("threshold_gte")),
            "alert_if":"LTE" if "threshold_lte" in assessment else "GTE",
            "tick":assessment["latest_tick"]}
    context={"classification":"MODEL_GENERATED_OBSERVATION_REVIEW_ONLY",
             "candidates":list(candidates.values()),"projection_sha256":projection["projection_sha256"]}
    return context,candidates,alias_map


def review_modeled_projection(projection,analyst_provider,critic_provider,*,timeout_seconds=10):
    """Server-owned projection only. Reuse transport and strict citation validation.

    No persistent Run or Evidence identity is fabricated. Wire aliases are
    local to this review and translated back into modeled observation refs.
    """
    from dual_model_advisory import call,config,_validate,AdvisoryRejection
    from ai_invocation_ledger import validate_receipt
    if type(timeout_seconds) is not int or not 1<=timeout_seconds<=120:
        raise ValueError("invalid review timeout")
    a,c=config(analyst_provider),config(critic_provider)
    if a["model"]==c["model"] or a["endpoint"]==c["endpoint"]:
        raise ValueError("distinct providers required")
    context,candidates,alias_map=modeled_review_context(projection)
    result={"classification":"SYNTHETIC_MODELED_AI_ADVISORY","state":"UNKNOWN",
            "reason":"NO_CURRENT_ALERT" if not candidates else "MODEL_REVIEW_INCOMPLETE",
            "projection_sha256":projection["projection_sha256"],"context_sha256":digest(context),
            "through_tick":projection["through_tick"],"analyst":None,"critic":None,
            "invocations":[],"root_cause":"UNKNOWN","confidence":None,
            "observed_evidence":[],"causality_established":False,"action_authorized":False,
            "production_authorized":False,"operational_decision":"DENY",
            "receipt_persisted":False,"tenant_acl_qualified":False,"model_independence_attested":False}
    if not candidates:return result
    if len(candidates)>24 or len(alias_map)>64:
        result["reason"]="CONTEXT_LIMIT"
        return result
    selection=None
    for role,provider in (("ANALYST",a),("CRITIC",c)):
        payload=context if role=="ANALYST" else {**context,"candidates":[candidates[selection["candidate_id"]]],
            "analyst_selection":{k:selection[k] for k in ("candidate_id","evidence_ids")}}
        raw,receipt=call(role,provider,payload,timeout_seconds,domain="MODELED_OBSERVATION_V1")
        try:
            checked=_validate(raw,candidates,role,selection["candidate_id"] if role=="CRITIC" else None)
        except AdvisoryRejection as exc:
            if receipt["status"]=="RECEIVED":
                receipt.update(status="REJECTED",rejection_code=str(exc))
            result["invocations"].append(validate_receipt(receipt))
            return result
        receipt["status"]="VALIDATED"
        result["invocations"].append(validate_receipt(receipt))
        chosen=candidates.get(checked["candidate_id"])
        result[role.lower()]={"verdict":checked["verdict"],"candidate_id":checked["candidate_id"],
            "resource":chosen["resource"] if chosen else None,"metric":chosen["metric"] if chosen else None,
            "observation_refs":[alias_map[x] for x in checked["evidence_ids"]]}
        if checked["verdict"]=="ABSTAIN":
            result["reason"]="MODEL_ABSTAINED"
            return result
        if role=="ANALYST":selection=checked
    result["state"]="DISPUTED" if result["critic"]["verdict"]=="CHALLENGE_CANDIDATE" else "MODELED_ALERT_REVIEWED"
    result["reason"]="MODEL_CHALLENGE" if result["state"]=="DISPUTED" else "THRESHOLD_COMPATIBILITY_ONLY"
    return result
