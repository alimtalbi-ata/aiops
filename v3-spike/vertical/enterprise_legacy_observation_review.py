"""Read-only threshold review of historical application/endpoint model observations.

The public clock projection lacks subject binding. Never fabricate application,
user, observed Evidence, or a candidate for canonical ingestion/AI/Worker.
"""
from collections import Counter,defaultdict
from datetime import datetime
import math
from enterprise_context import digest

LIMITS={"http_error_rate":("percent",100,10),
        "request_timeout_rate":("percent",100,10),
        "device_error_count":("count",10**6,5)}
# Public, bounded legacy observation contract. No scenario identity, subject,
# truth label or expected outcome is imported from the private generator.
PAIRS={
    ("NODE-CI-ENT-ASSET-LYO","http_error_rate"):"application",
    ("NODE-CI-ROOT","request_timeout_rate"):"application",
    ("NODE-CI-ROOT","http_error_rate"):"application",
    ("NODE-CI-ENT-PC-FIN-01","device_error_count"):"endpoint",
    ("NODE-CI-ENT-PC-SALES-01","device_error_count"):"endpoint",
    ("NODE-CI-ENT-PC-HR-01","device_error_count"):"endpoint",
}
STATES=("UNCORROBORATED_MODELED_ALERT","WITHIN_MODELED_RANGE","CONFLICTING_SAMPLES","NO_CURRENT_SAMPLE")
FIELDS={"resource","metric","unit","tick","occurred_at","value","classification","production_authorized"}

def require(ok,reason):
    if not ok:raise ValueError(reason)

def topology_reference(graph,resource,family):
    """CMDB associations only; a relationship is not an observed subject."""
    kind=graph.nodes[resource]["type"]
    require((family=="endpoint" and kind=="endpoint") or
            (family=="application" and kind in ("asset","service")),
            "legacy resource type mismatch")
    links=set()
    users=set()
    apps=set()
    def link(a,b,relation):
        links.add((a,b,relation))
    if family=="endpoint":
        users=graph.reverse({resource},"uses_device")
        for user in users:
            link(user,resource,"uses_device")
            for app in graph.forward({user},"uses"):
                apps.add(app);link(user,app,"uses")
            for group in graph.forward({user},"member_of"):
                for app in graph.forward({group},"uses"):
                    apps.add(app);link(user,group,"member_of");link(group,app,"uses")
    else:
        services=graph.forward({resource},"hosts") if kind=="asset" else set()
        for service in services:link(resource,service,"hosts")
        for dependency in {resource}|services:
            for app in graph.reverse({dependency},"depends_on"):
                apps.add(app);link(app,dependency,"depends_on")
    result={"classification":"SYNTHETIC_CMDB_REFERENCE_ONLY",
            "resource":resource,"resource_type":kind,
            "associated_application_ids":sorted(apps),
            "associated_user_ids":sorted(users),
            "relations":[{"source_id":a,"target_id":b,"relation_type":rel}
                         for a,b,rel in sorted(links)],
            "subject_binding":"UNAVAILABLE","exposure":"UNKNOWN",
            "observed_outage_established":False,"action_authorized":False,
            "production_authorized":False}
    return {**result,"reference_sha256":digest(result)}

def review_legacy(rows,graph,*,through_tick,lookback_ticks=4):
    require(type(through_tick) is int and 1<=through_tick<=120 and type(lookback_ticks) is int
        and 1<=lookback_ticks<=8 and isinstance(rows,list) and len(rows)<=1080,"invalid bounded window")
    buckets=defaultdict(dict)
    occurrences=0
    for row in rows:
        require(isinstance(row,dict) and set(row)==FIELDS and isinstance(row["resource"],str)
            and isinstance(row["metric"],str) and type(row["tick"]) is int and 1<=row["tick"]<=through_tick,
            "invalid observation")
        pair=(row["resource"],row["metric"])
        if pair not in PAIRS or row["tick"]<max(1,through_tick-lookback_ticks+1):continue
        unit,maximum,threshold=LIMITS[row["metric"]]
        value=row["value"]
        require(row["resource"] in graph.nodes and row["classification"]=="MODEL_GENERATED_OBSERVATION"
            and row["production_authorized"] is False and row["unit"]==unit
            and type(value) in (int,float) and math.isfinite(value) and 0<=value<=maximum
            and (unit!="count" or type(value) is int),"invalid legacy metric")
        at=row["occurred_at"]
        require(isinstance(at,str) and datetime.strptime(at,"%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%dT%H:%M:%SZ")==at,
            "invalid legacy timestamp")
        occurrences+=1
        buckets[pair][digest(row)]=row
    assessments=[]
    for resource,metric in sorted(PAIRS):
        require(resource in graph.nodes,"missing expected legacy topology resource")
        samples=buckets.get((resource,metric),{})
        latest=max((r["tick"] for r in samples.values()),default=None)
        recent=sorted((h,r["value"]) for h,r in samples.items() if r["tick"]==latest)
        values=sorted({v for _,v in recent})
        threshold=LIMITS[metric][2]
        state=("NO_CURRENT_SAMPLE" if latest!=through_tick else "CONFLICTING_SAMPLES" if len(values)!=1
            else "UNCORROBORATED_MODELED_ALERT" if values[0]>=threshold else "WITHIN_MODELED_RANGE")
        assessments.append({"resource":resource,"metric":metric,"family":PAIRS[(resource,metric)],
            "unit":LIMITS[metric][0],"latest_tick":latest,"sample_values":values,"threshold_gte":threshold,
            "sample_status":"ABSENT_IN_WINDOW" if latest is None else "STALE" if latest!=through_tick else "CURRENT",
            "disposition":state,"sample_sha256":[h for h,_ in recent],
            "application_id":None,"user_id":None,"exposure":"UNKNOWN",
            "topology_reference":topology_reference(graph,resource,PAIRS[(resource,metric)])})
    counts=Counter(a["disposition"] for a in assessments)
    result={"classification":"LEGACY_MODELED_METRIC_REVIEW_ONLY_V2","through_tick":through_tick,
        "lookback_ticks":lookback_ticks,"occurrences":occurrences,"unique":sum(len(v) for v in buckets.values()),
        "series":len(assessments),"counts":{k:counts[k] for k in STATES},"assessments":assessments,
        "thresholds_calibrated":False,"subject_binding":"UNAVAILABLE","exposure":"UNKNOWN","root_cause":"UNKNOWN",
        "observed_recovery_established":False,"observed_outage_established":False,"canonical_ingestion_qualified":False,
        "inference_performed":False,"incidents_created":False,"action_authorized":False,
        "production_authorized":False,"operational_decision":"DENY"}
    return {**result,"projection_sha256":digest(result)}


# Model-only differential checks. An application associated with a service
# is not necessarily the application that emitted the symptom.
_CHECKS = {
    "packet_loss": ("NETWORK", "Comparer les pertes sur deux chemins indépendants."),
    "probe_loss_pct": ("NETWORK", "Répéter la sonde depuis un autre réseau."),
    "dns_failure_rate": ("DNS", "Comparer la résolution sur un second résolveur."),
    "resolution_latency_ms": ("DNS", "Comparer le délai DNS et le délai de connexion."),
    "remaining_validity_days": ("TLS", "Vérifier la chaîne présentée et la date du certificat."),
    "capacity_used": ("STORAGE", "Vérifier la capacité du volume et les erreurs en écriture."),
    "io_latency_ms": ("STORAGE", "Comparer les files de la baie et les délais côté hôte."),
    "auth_failure_rate": ("IDENTITY", "Comparer les échecs et les connexions témoins du service d’identité."),
    "connection_failure_rate": ("APP_DEPENDENCY", "Tester la connexion au cache depuis le service."),
    "connection_pool_used": ("APP_DEPENDENCY", "Vérifier les attentes du pool de connexions."),
}


def differential_checks(legacy, projection, graph, *, lab_rules=None):
    """Use only the two reviews computed from the same clock snapshot."""
    from enterprise_correlation import dependency_path
    tick = legacy["through_tick"]
    require(projection["through_tick"] == tick and projection["lookback_ticks"] == legacy["lookback_ticks"],
            "mismatched windows")
    output = []
    for symptom in legacy["assessments"]:
        if symptom["family"] != "application" or symptom["disposition"] != "UNCORROBORATED_MODELED_ALERT":
            continue
        checks = []
        apps = symptom["topology_reference"]["associated_application_ids"]
        # A second current metric on the same service can justify inspecting
        # logs. An endpoint association or another application's alert cannot.
        candidates = list(projection["detection_review"]["assessments"])
        if lab_rules:
            for peer in legacy["assessments"]:
                if (peer["family"] == "application" and peer["resource"] == symptom["resource"]
                        and peer["metric"] != symptom["metric"] and peer["latest_tick"] == tick
                        and peer["disposition"] == "UNCORROBORATED_MODELED_ALERT"
                        and (peer["resource"], peer["metric"]) in lab_rules):
                    refs = [{"event_id": "model-sample-"+sha, "sha256": sha}
                            for sha in symptom["sample_sha256"] + peer["sample_sha256"]]
                    candidates.append(dict(peer, disposition="UNCORROBORATED_ALERT", signal_refs=refs))
        for item in candidates:
            rule = (lab_rules or {}).get((item["resource"], item["metric"]), _CHECKS.get(item["metric"]))
            if not rule or item["latest_tick"] != tick or item["disposition"] != "UNCORROBORATED_ALERT":
                continue
            paths = {}
            for app in apps:
                path = dependency_path(graph, app, item["resource"])
                if path:
                    paths[app] = path
            if paths:
                checks.append({"family": rule[0], "next_check": rule[1],
                               "resource": item["resource"], "metric": item["metric"],
                               "signal_refs": item["signal_refs"], "possible_paths": paths})
        output.append({"symptom": symptom["metric"], "resource": symptom["resource"],
                       "sample_sha256": symptom["sample_sha256"], "checks": checks,
                       "classification": "MODELED_CO_OCCURRENCE_ONLY",
                       "subject_binding": "UNAVAILABLE", "root_cause": "UNKNOWN",
                       "causality_established": False, "operational_decision": "DENY",
                       "action_authorized": False, "production_authorized": False})
    return output
