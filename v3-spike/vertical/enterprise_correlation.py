"""Read-only bounded temporal/topological candidate projection, not incident publication."""
import re
from datetime import datetime
from collections import defaultdict,deque
from enterprise_context import digest, normalize
from ingestion_demo import ingest

VERSION="E15_TEMPORAL_TOPOLOGY_PREVIEW_V1"
def timestamp(value):
    return datetime.strptime(value,"%Y-%m-%dT%H:%M:%SZ")

def dependency_path(graph,start,end):
    # Edges point from dependent to dependency. Containment, membership and
    # shared user/app access alone do not establish technical dependency.
    edges=defaultdict(list)
    for a,b,r in graph.edges:
        if r in ("requires","depends_on","depends"):
            edges[a].append((b,a,b,r))
        elif r=="hosts":
            edges[b].append((a,a,b,r))
    pending=deque([(start,[])])
    seen={start}
    while pending:
        node,path=pending.popleft()
        if len(path)>=8: continue
        for other,a,b,r in sorted(edges[node]):
            if other in seen: continue
            step={"source_id":a,"target_id":b,"relation_type":r}
            new=path+[step]
            if other==end: return new
            seen.add(other)
            pending.append((other,new))
    return None

_CONTEXT = {"application_id": "applications", "group_id": "groups", "user_id": "users"}


def compatible(a,b):
    # Explicitly disjoint app/group/user contexts must not be joined.
    return all(not(a.get(k) and b.get(k) and a[k]!=b[k]) for k in _CONTEXT)


def in_scope(context, exposure):
    """A shared dependency can serve applications outside the dependent's scope."""
    return all(not context.get(k) or context[k] in exposure[field] for k, field in _CONTEXT.items())


def consistent_context(graph, contexts):
    # An unscoped timeout must not bridge disjoint sessions. A group and a
    # user can also be incompatible even when supplied on different events.
    merged = {}
    for context in contexts:
        if not compatible(merged, context):
            return False
        merged.update({k: context[k] for k in _CONTEXT if context.get(k)})
    return ("group_id" not in merged or "user_id" not in merged
            or merged["group_id"] in graph.forward({merged["user_id"]}, "member_of"))

def preview(records,graph,window_seconds=120,*,allow_modeled_observation=False):
    if type(window_seconds) is not int or not 1<=window_seconds<=3600:
        raise ValueError("invalid bounded window")
    normalized=ingest(records,allow_modeled_observation=allow_modeled_observation)
    partitions=defaultdict(list)
    undated=[]
    exposures={}
    for incident in normalized["incidents"]:
        root=incident["resource"]
        exposures[root]=graph.scope(root)
        for event in incident["evidence"]:
            scope=event.get("enterprise")
            if scope is None:
                undated.append({"event_id":event["event_id"],"resource":root,"sha256":event["sha256"],
                                "state":"TIMESTAMP_UNAVAILABLE"})
                continue
            kind=event["source"].split(":",1)[0]
            if allow_modeled_observation is True:
                graph.validate_signal(root,normalize(scope,kind),allow_modeled_observation=True)
            else:
                graph.validate_signal(root,normalize(scope,kind))
            key=(root,*(scope.get(k,"") for k in ("asset_id","application_id","group_id","user_id")))
            partitions[key].append(event)
    groups=[]
    for key,events in sorted(partitions.items()):
        root,*ids=key
        scope={k:v for k,v in zip(("asset_id","application_id","group_id","user_id"),ids) if v}
        events.sort(key=lambda e:(e["enterprise"]["occurred_at"],e["event_id"]))
        chunks=[]
        for event in events:
            at=event["enterprise"]["occurred_at"]
            if not chunks or (timestamp(at)-timestamp(chunks[-1][0]["enterprise"]["occurred_at"])).total_seconds()>window_seconds:
                chunks.append([])
            chunks[-1].append(event)
        for chunk in chunks:
            refs=[{"event_id":e["event_id"],"sha256":e["sha256"],"source":e["source"],
                   "occurred_at":e["enterprise"]["occurred_at"]} for e in chunk]
            group={"resource":root,"scope":scope,"first_at":refs[0]["occurred_at"],"last_at":refs[-1]["occurred_at"],
                   "event_count":len(refs),"distinct_source_labels":len({e["source"] for e in refs}),
                   "independent_sources_verified":False,"signals":refs}
            groups.append({"candidate_group_id":"TC-"+digest([VERSION,window_seconds,group])[:24],**group})
    groups.sort(key=lambda g:(g["first_at"],g["resource"],g["candidate_group_id"]))
    candidates=[]
    for i,a in enumerate(groups):
        for b in groups[i+1:]:
            if a["resource"]==b["resource"] or not compatible(a["scope"],b["scope"]): continue
            gap=max(0,int((timestamp(b["first_at"])-timestamp(a["last_at"])).total_seconds()))
            if gap>window_seconds: continue
            for dependent,dependency in ((a,b),(b,a)):
                if (not in_scope(dependency["scope"], exposures[dependent["resource"]])
                        or not consistent_context(graph, (dependent["scope"], dependency["scope"]))):
                    continue
                path=dependency_path(graph,dependent["resource"],dependency["resource"])
                if path:
                    candidates.append({"dependent_group_id":dependent["candidate_group_id"],"dependency_group_id":dependency["candidate_group_id"],
                                       "dependent_resource":dependent["resource"],"dependency_resource":dependency["resource"],
                                       "gap_seconds":gap,"path":path,"relationship":"TEMPORAL_DEPENDENCY_CANDIDATE_NOT_CAUSAL_PROOF"})
    candidates.sort(key=lambda c:(c["gap_seconds"],c["dependent_group_id"],c["dependency_group_id"]))
    result = {"classification":"SYNTHETIC_TEMPORAL_CORRELATION_PREVIEW","version":VERSION,
            "window_seconds":window_seconds,"tenant":"synthetic-demo",
            "graph_sha256":digest({"nodes":sorted(graph.nodes.values(),key=lambda n:n["node_id"]),"edges":sorted(graph.edges)}),
            "received":normalized["ingestion"]["received"],"unique":normalized["ingestion"]["unique"],
            "groups":groups,"undated":sorted(undated,key=lambda e:(e["resource"],e["event_id"])),
            "candidate_count":len(candidates),"candidates":candidates[:100],"candidates_truncated":len(candidates)>100,
            "causality_established":False,"incidents_created":False,"production_authorized":False,"operational_decision":"DENY"}

    pairs = list(datacenter_pairs(normalized["incidents"], graph, window_seconds))
    cascades = cascade_reviews(pairs, graph, window_seconds)
    if cascades:
        result["cascade_reviews"] = cascades
    storage = storage_reviews(pairs)
    link_candidates(storage, graph, window_seconds, storage=True)
    prioritize_checks(cascades + storage)
    if storage:
        result["storage_reviews"] = storage
    reviews = sql_reviews(normalized["incidents"], graph, window_seconds)
    if reviews:
        result["sql_reviews"] = reviews
    return result


# Full lines only. Never copy arbitrary input into a diagnostic.
_SQL_LINES = {
    "SQL_TIMEOUT": ("canceling statement due to statement timeout", "statement timeout expired",
                    "délai d'exécution de la requête dépassé"),
    "LOCK_WAIT_HIGH": ("database lock wait above threshold", "attente de verrou supérieure au seuil"),
    "LOCK_WAIT_NORMAL": ("database lock wait within normal range", "attente de verrou normale"),
    "IO_WAIT_HIGH": ("storage i/o wait above threshold", "attente e/s supérieure au seuil"),
    "IO_WAIT_NORMAL": ("storage i/o wait within normal range", "attente e/s normale"),
}


def sql_signal(text):
    if text in _SQL_LINES:
        return text
    line = " ".join(text.split()).casefold().replace("’", "'").removesuffix(".")
    line = re.sub(r"^(error|warning|info|erreur|avertissement): *", "", line)
    return next((tag for tag, phrases in _SQL_LINES.items() if line in phrases), None)


def sql_hypotheses(db, paths, evidence, conflicts):
    """Prioritize checks by consistency, never by log volume or arrival order."""
    hypotheses = []
    for resource in [db, *sorted(paths)]:
        lock = resource == db
        prefix = "LOCK_WAIT_" if lock else "IO_WAIT_"
        def ids(state):
            return sorted(r["event_id"] for r in evidence
                          if r["resource"] == resource and r["message"] == prefix + state)
        high, normal = ids("HIGH"), ids("NORMAL")
        normal.extend(ref["event_id"] for ref in conflicts if ref["resource"] == resource
                      and ref["message"] == prefix + "NORMAL")
        if not high:
            continue
        hypotheses.append({
            "family": "SQL_LOCK_CONTENTION" if lock else "STORAGE_IO_DELAY",
            "resource": resource, "support_ids": high, "counter_ids": normal,
            "consistency": "CONFLICTING" if normal else "SUPPORTED",
            "next_check": "Inspect blocking sessions" if lock else "Compare host and array latency",
        })
    hypotheses.sort(key=lambda h: (bool(h["counter_ids"]), h["resource"]))
    for h in hypotheses:
        h["rank"] = 1 + int(bool(h["counter_ids"]) and not hypotheses[0]["counter_ids"])
    return hypotheses


def sql_reviews(incidents, graph, window_seconds):
    """Review validated LAB logs in one preview. Never infer a LUN from app scope."""
    signals = []
    for incident in incidents:
        root = incident["resource"]
        for event in incident["evidence"]:
            scope = event.get("enterprise", {})
            if (not event["source"].startswith("log:") or scope.get("asset_id") != root
                    or "scenario" in scope):
                continue
            message = sql_signal(scope.get("message", ""))
            if message is None:
                continue
            ref = {k: event[k] for k in ("event_id", "sha256", "source")}
            ref.update(resource=root, occurred_at=scope["occurred_at"], message=message)
            signals.append((timestamp(scope["occurred_at"]), root, scope, ref))

    signals.sort(key=lambda item: (item[0], item[3]["event_id"]))
    reviews = []
    for at, db, context, timeout in signals:
        if timeout["message"] != "SQL_TIMEOUT" or graph.nodes[db]["type"] != "database":
            continue
        evidence = [timeout]
        exposure = graph.scope(db)
        contexts = [context]
        locks, io = set(), set()
        simultaneous = []
        paths = {}
        for when, root, scope, ref in signals:
            if not 0 <= (at - when).total_seconds() <= window_seconds or not consistent_context(graph, (context, scope)):
                continue
            message = ref["message"]
            if root == db and message.startswith("LOCK_WAIT_"):
                contexts.append(scope)
                if when == at:
                    simultaneous.append(ref)
                    continue
                locks.add(message)
            elif message.startswith("IO_WAIT_") and graph.nodes[root]["type"] == "storage":
                if not in_scope(scope, exposure):
                    continue
                path = dependency_path(graph, db, root)
                if not path:
                    continue
                contexts.append(scope)
                if when == at:
                    simultaneous.append(ref)
                    continue
                paths[root] = path
                io.add(message)
            else:
                continue
            evidence.append(ref)

        family, resource = "UNKNOWN", None
        check = "Compare database lock waits and I/O waits on mapped storage"
        if len(paths) == 1:
            if locks == {"LOCK_WAIT_HIGH"} and io == {"IO_WAIT_NORMAL"}:
                family, resource = "SQL_LOCK_CONTENTION", db
                check = "Inspect blocking sessions and transaction timestamps"
            elif locks == {"LOCK_WAIT_NORMAL"} and io == {"IO_WAIT_HIGH"}:
                family, resource = "STORAGE_IO_DELAY", next(iter(paths))
                check = "Verify database volume mapping and independent host and array observations"
        # A simultaneous contradiction can veto a choice but cannot
        # supply a missing control or establish temporal precedence.
        conflicts = [ref for ref in simultaneous
                     if any(old["resource"] == ref["resource"]
                            and old["message"] != ref["message"] for old in evidence[1:])
                     or (ref["message"] == "IO_WAIT_HIGH" and ref["resource"] not in paths)]
        if conflicts:
            family, resource = "UNKNOWN", None
            check = "Resolve simultaneous observations using finer timestamps and independent probes"
        if not consistent_context(graph, contexts):
            # Keep source events in the preview groups, never pool their
            # votes or present mixed-session evidence as a ranked diagnosis.
            family, resource = "UNKNOWN", None
            check = "Separate application, group and user contexts before comparing SQL and I/O waits"
            evidence, paths, conflicts = [timeout], {}, []
        hypotheses = sql_hypotheses(db, paths, evidence, conflicts)
        evidence.extend(conflicts)
        reviews.append({"hypotheses": hypotheses, "timeout_id": timeout["event_id"], "family": family,
                        "simultaneous_counter_ids": [ref["event_id"] for ref in conflicts],
                        "candidate_resource": resource, "evidence": evidence,
                        "dependency_paths": paths, "next_check": check,
                        "causality_established": False, "operational_decision": "DENY",
                        "production_authorized": False})
    return reviews


# LAB indicators only. A single series cannot establish cause or blast radius.
_STORAGE = {
    ("san_path", "active_paths"): ("count", "paths", "Check host paths and fabric ports"),
    ("san_volume", "io_latency_ms"): ("ms", "rise", "Compare host queue and array latency"),
    ("san_volume", "free_bytes"): ("bytes", "zero", "Verify volume allocation and write errors"),
    ("san_controller", "health_status"): ("binary", "zero", "Check peer controller and failover"),
    ("san_volume", "replication_lag_seconds"): ("seconds", "rise", "Compare replication backlog and link state"),
    ("san_fabric", "fc_link_errors"): ("count", "rise", "Compare counters at both ends of the FC link"),
    ("nas_share", "quota_free_bytes"): ("bytes", "zero", "Compare share quota with pool capacity"),
    ("nas_share", "client_probe_ok"): ("binary", "zero", "Compare another client, network path and NAS service"),
    ("nas_node", "node_health"): ("binary", "zero", "Verify cluster membership and peer health"),
    ("nas_share", "protocol_latency_ms"): ("ms", "rise", "Compare client RTT and server processing"),
    ("nas_volume", "snapshot_job_state"): ("binary", "zero", "Inspect snapshot job and last valid restore point"),
    ("object_pool", "usable_bytes"): ("bytes", "zero", "Check usable pool capacity and write result"),
    ("object_endpoint", "http_5xx_rate"): ("percent", "rise", "Compare endpoint and upstream server logs"),
    ("object_pool", "replica_health"): ("binary", "zero", "Check replica count and independent reads"),
    ("object_bucket", "replication_lag_seconds"): ("seconds", "rise", "Check bucket replication queue"),
    ("object_endpoint", "http_403_rate"): ("percent", "rise", "Compare same-object access with an authorized control identity"),
}


def storage_indicator(asset_type, metric, unit, values):
    """No campaign, event ID, phase, message or expected answer enters this rule."""
    rule = _STORAGE.get((asset_type, metric))
    if not rule or rule[0] != unit or len(values) != 2:
        return "UNKNOWN"
    before, after = values
    if rule[1] == "paths" and before > after:
        return "NO_ACTIVE_PATH" if after == 0 else "REDUCED_PATH_REDUNDANCY"
    if rule[1] == "zero" and before > 0 and after == 0:
        return "EXHAUSTED" if unit == "bytes" else "HEALTH_CHECK_FAILED"
    if rule[1] == "rise" and after > before:
        if metric == "http_403_rate":
            return "ACCESS_REFUSALS_INCREASED"
        if metric == "http_5xx_rate":
            return "SERVER_ERRORS_INCREASED"
        return "INCREASE_OBSERVED"
    return "UNKNOWN"


def datacenter_pairs(incidents, graph, window_seconds):
    """Pair only validated Datacenter metrics from the same synthetic tick."""
    groups = defaultdict(list)
    for incident in incidents:
        root = incident["resource"]
        kind = graph.nodes[root]["type"]
        for event in incident["evidence"]:
            scope = event.get("enterprise", {})
            meta = scope.get("scenario", {})
            if (not event["source"].startswith("metric:") or scope.get("asset_id") != root
                    or meta.get("campaign") != "ENTERPRISE_DATACENTER_V3"
                    or (kind, meta["metric"]) not in _STORAGE.keys() | _INFRA.keys()):
                continue
            key = (root, kind, meta["tick"], meta["metric"], meta["unit"], event["source"])
            groups[key].append({"occurred_at": scope["occurred_at"], "value": meta["value"],
                                "sha256": event["sha256"], "event_id": event["event_id"]})
    for (root, kind, tick, metric, unit, source), samples in sorted(groups.items()):
        samples.sort(key=lambda s: (s["occurred_at"], s["sha256"]))
        gap = (timestamp(samples[-1]["occurred_at"]) - timestamp(samples[0]["occurred_at"])).total_seconds()
        values = [s["value"] for s in samples] if 0 < gap <= window_seconds else []
        yield root, kind, tick, metric, unit, source, samples, values


def storage_reviews(pairs):
    output = []
    for root, kind, tick, metric, unit, source, samples, values in pairs:
        if (kind, metric) not in _STORAGE:
            continue
        indicator = storage_indicator(kind, metric, unit, values)
        output.append({"resource": root, "tick": tick, "metric": metric, "unit": unit,
                       "source": source, "indicator": indicator, "evidence": samples,
                       "next_check": _STORAGE[kind, metric][2] if indicator != "UNKNOWN"
                       else "Verify a distinct earlier reference and current sample",
                       "classification": "MODELED_STORAGE_REVIEW", "causality_established": False,
                       "production_authorized": False, "operational_decision": "DENY"})
    return output


# Direction of deterioration, symptom, independent check. No outage inference.
_INFRA = {
    ("site_power", "site_power_available"): (-1, "SITE_INPUT_LOSS", "Check UPS output and alternate feed"),
    ("ups", "input_power_available"): (-1, "UPS_INPUT_LOSS", "Check output voltage and autonomy"),
    ("ups", "battery_health"): (-1, "BATTERY_RESERVE_DEGRADED", "Test reserve under load"),
    ("pdu", "outlet_power_watts"): (-1, "OUTLET_LOAD_DROP", "Check outlet state and alternate feed"),
    ("power_supply", "healthy_power_supplies"): (-1, "FEWER_HEALTHY_SUPPLIES", "Check remaining feed and host heartbeat"),
    ("cooling", "rack_temperature_celsius"): (1, "RACK_TEMPERATURE_RISE", "Compare rack sensors and airflow"),
    ("esxi_host", "host_health"): (-1, "HOST_HEALTH_DROP", "Check heartbeat and VM failover"),
    ("nova_compute", "service_health"): (-1, "COMPUTE_HEALTH_DROP", "Check scheduler and instance probes"),
    ("virtual_network", "probe_loss_pct"): (1, "PROBE_LOSS_INCREASE", "Repeat from an independent network path"),
    ("load_balancer", "active_connections"): (1, "CONNECTIONS_INCREASE", "Compare configured limit and rejected requests"),
    ("firewall", "session_utilization_pct"): (1, "SESSION_USAGE_INCREASE", "Check session drops and new connections"),
}


def cascade_reviews(pairs, graph, window_seconds):
    reviews = []
    for root, kind, tick, metric, unit, source, samples, values in pairs:
        rule = _INFRA.get((kind, metric))
        if not rule:
            continue
        direction, symptom, check = rule
        supported = len(values) == 2 and direction * (values[1] - values[0]) > 0
        paths = {}
        if supported:
            for app in sorted(graph.scope(root)["applications"]):
                path = dependency_path(graph, app, root)
                if path:
                    paths[app] = path
        reviews.append({"classification": "MODELED_CASCADE_REVIEW", "resource": root,
                        "tick": tick, "metric": metric, "unit": unit, "source": source,
                        "indicator": symptom if supported else "UNKNOWN", "evidence": samples,
                        "potential_application_paths": paths, "upstream_candidates": [],
                        "next_check": check if supported else "Verify reference and current sample",
                        "application_outage_established": False, "causality_established": False,
                        "production_authorized": False, "operational_decision": "DENY"})
    link_candidates(reviews, graph, window_seconds)
    return reviews


# Only investigate a storage dependency when the metric pair supports it.
# For example, access denials alone do not explain replication lag.
_STORAGE_LINKS = {
    ("health_status", "active_paths"), ("fc_link_errors", "active_paths"),
    ("node_health", "client_probe_ok"), ("node_health", "protocol_latency_ms"),
    ("http_5xx_rate", "replication_lag_seconds"),
}


def upstream_structure(links):
    """Count distinct observed paths without counting intermediate nodes twice."""
    paths = {tuple((edge["source_id"], edge["relation_type"], edge["target_id"])
                   for edge in link["dependency_path"]) for link in links}
    if not paths:
        return "NONE"
    # All paths start at the effect. Each prefix belongs to the same route
    # as a longer path. A fork below a common prefix is still two routes.
    prefixes = {path[:n] for path in paths for n in range(1, len(path))}
    if len(paths - prefixes) > 1:
        return "COMPETING_PATHS"
    return "SAME_PATH" if len(paths) > 1 else "SINGLE_PATH"


def link_candidates(reviews, graph, window_seconds, *, storage=False):
    for effect in reviews:
        effect["upstream_candidates"] = []
        effect["upstream_structure"] = "NONE"
        if effect["indicator"] == "UNKNOWN":
            continue
        for cause in reviews:
            if storage and (cause["metric"], effect["metric"]) not in _STORAGE_LINKS:
                continue
            if (cause["indicator"] in {"UNKNOWN", "BATTERY_RESERVE_DEGRADED", "FEWER_HEALTHY_SUPPLIES"}
                    or cause["source"] != effect["source"]
                    or cause["resource"] == effect["resource"]):
                continue
            earlier, later = cause["evidence"][-1], effect["evidence"][-1]
            gap = (timestamp(later["occurred_at"]) - timestamp(earlier["occurred_at"])).total_seconds()
            if not 0 < gap <= window_seconds:
                continue
            # A request represents one modeled run. Only consecutive clock
            # ticks on the exact one-minute cadence can extend a chain.
            steps = effect["tick"] - cause["tick"]
            if steps != 0 and (steps != 1 or gap != 60):
                continue
            path = dependency_path(graph, effect["resource"], cause["resource"])
            if path:
                effect["upstream_candidates"].append({"resource": cause["resource"],
                    "evidence_id": earlier["event_id"], "sha256": earlier["sha256"],
                    "tick_delta": steps, "gap_seconds": int(gap), "dependency_path": path})
        effect["upstream_structure"] = upstream_structure(effect["upstream_candidates"])


def prioritize_checks(reviews):
    """Fixed investigation tiers, not probabilities or confirmed causes."""
    upstream = {(link["evidence_id"], link["sha256"])
                for review in reviews for link in review.get("upstream_candidates", [])}
    for review in reviews:
        signal = review["evidence"][-1]
        indicator = review["indicator"]
        if indicator == "UNKNOWN":
            tier, reason = None, "INSUFFICIENT_EVIDENCE"
        elif (signal["event_id"], signal["sha256"]) in upstream:
            tier, reason = 1, "PRECEDES_DEPENDENT_SIGNAL"
        elif indicator in {"BATTERY_RESERVE_DEGRADED", "FEWER_HEALTHY_SUPPLIES",
                           "REDUCED_PATH_REDUNDANCY", "CONNECTIONS_INCREASE"}:
            tier, reason = 3, "VERIFY_RESERVE_OR_LOAD"
        else:
            tier, reason = 2, "OBSERVED_CHANGE"
        review["check_priority"] = tier
        review["priority_reason"] = reason
