"""Generate LAB windows through the existing ingestion path. No access to live systems."""
import json
from pathlib import Path
from datetime import datetime, timedelta, timezone

from enterprise_context import P, digest
from enterprise_correlation import dependency_path
from enterprise_legacy_observation_review import LIMITS
from enterprise_observation_correlation import METRICS, REVIEW_LIMITS, LOW_IS_ALERT
from gamma_cmdb_controls import EXTRA
from gamma_lab_guides import SCOPED, scoped_guidance
from gamma_scenario_guides import GUIDES
from gamma_rag_score import cmdb_graph
from gamma_cmdb_blind import require, check_wire
from ingestion_demo import ingest

# Explicit resource and metric contract, not derived from labels in the generated batches.
EXTENSION = {
    (P+"WAN", "packet_loss"): "WAN_LOSS",
    (P+"NET-LYO", "packet_loss"): "LOCAL_NETWORK_LOSS",
    (P+"STORAGE-PAR", "capacity_used"): "DISK_FULL",
    (P+"IDENTITY", "auth_failure_rate"): "AUTH_FAILURE",
    (P+"DB-CRM", "connection_pool_used"): "DB_POOL_EXHAUSTION",
    (P+"ASSET-LYO", "http_error_rate"): "HR_HTTP_ERRORS",
    (P+"PC-FIN-01", "device_error_count"): "FIN_DEVICE_FAILURE",
    (P+"PC-SALES-01", "device_error_count"): "SALES_DEVICE_FAILURE",
    (P+"PC-HR-01", "device_error_count"): "HR_DEVICE_FAILURE",
}
AT = "2026-01-01T09:00:00Z"


def paths(graph, resource):
    paths = []
    for app, record in sorted(graph.nodes.items()):
        if record["type"] != "application":
            continue
        path = dependency_path(graph, app, resource)
        if path:
            chain = [app]
            for edge in path:
                a, b = edge["source_id"], edge["target_id"]
                if edge["relation_type"] == "hosts":
                    a, b = b, a
                require(a == chain[-1], "broken path")
                chain.append(b)
            require(chain[-1] == resource, "foreign destination")
            paths.append(dict(application=record["name"], nodes=chain, edges=path))
    return paths


def nearby(graph, resource):
    """Separate individual access and technical neighbours from application dependencies."""
    links = []
    node = graph.nodes[resource]
    if node["type"] == "endpoint":
        for user in sorted(graph.reverse({resource}, "uses_device")):
            for group in sorted(graph.forward({user}, "member_of")):
                for app in sorted(graph.forward({group}, "uses")):
                    if graph.nodes[app]["type"] == "application":
                        links.append(dict(kind="access", user=user, group=group, application=app))
    else:
        for a,b,relation in sorted(graph.edges):
            if relation == "requires" and resource in (a,b):
                links.append(dict(kind="requires", source=a, target=b))
    return links


def rules():
    known = scoped_guidance()[0]
    graph = cmdb_graph(True)
    labels = json.loads(Path(__file__).with_name("gamma_horizon_fr.json").read_text(encoding="utf-8"))
    identities = {pair: name for pair, (_,name) in SCOPED.items()} | EXTRA | EXTENSION
    require(len(identities) == 59 and set(identities.values()) == set(GUIDES) == set(labels),
            "rule inventory changed")
    result = []
    for (resource, metric), name in sorted(identities.items()):
        if metric in LIMITS:
            unit, maximum, threshold = LIMITS[metric]
        else:
            unit, _, maximum = METRICS[metric]
            threshold = REVIEW_LIMITS[metric]
        title, indicator = labels[name]
        # Preserve neutral, shared-service wording for the CRM and Payments rules.
        guide = known.get((resource, metric), (None, GUIDES[name]))[1]
        routes = paths(graph, resource)
        result.append(dict(resource=resource, metric=metric, unit=unit, maximum=maximum,
                           threshold=threshold, low=metric in LOW_IS_ALERT, guide=guide,
                           title=title, indicator=indicator, paths=routes,
                           nearby=[] if routes else nearby(graph, resource)))
    return result


def batches():
    import enterprise_scenarios as e10
    import enterprise_datacenter_scenarios as dc
    import enterprise_catalog_v2 as v2
    for tick in range(1,9):
        for batch in e10.batches(dict(tick=tick, simulated_at=AT)):
            yield "E10", batch
    for group, profile in (("Datacenter",dc), ("Expanded",v2)):
        for name in sorted(profile.BY_ID):
            yield group, profile.batch(name, 1, AT)


def derive(group, batch):
    report = ingest(batch)
    incident, = report["incidents"]
    require(report["ingestion"]["unique"] == 4 and incident["policy"] == "DENY"
            and incident["production_authorized"] is False and incident["rca"]["status"] == "UNKNOWN",
            "unsafe or incomplete ingestion")
    entries, signals, digests = [], {}, {}
    labels = set()
    for evidence in incident["evidence"]:
        raw = evidence["enterprise"]
        item = raw["scenario"]
        labels.add(item["scenario_id"])
        phase = item["phase"]
        # Expanded message templates contain labels. They are never model input or operational evidence.
        if group == "Expanded" and phase in ("log","event"):
            continue
        public = dict(phase=phase, at=raw["occurred_at"])
        if phase in ("baseline","incident"):
            public.update(metric=item["metric"], unit=item["unit"], value=item["value"])
        else:
            public["message"] = raw["message"]
        key = digest(["gamma.horizon.v1", public])[:16]
        signals[key] = public
        digests[key] = evidence["sha256"]
        entries.append(dict(public, id=key, resource=incident["resource"],
                            metric=item["metric"], unit=item["unit"]))
    label, = labels
    options = {digest(["guide", text])[:16]: text for text in GUIDES.values()}
    wire = dict(signals=signals, choices=options)
    key = digest(wire)
    check_wire(key, wire)
    entries.sort(key=lambda r:r["at"])
    until = datetime.strptime(AT, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) + timedelta(seconds=3)
    window = dict(schema="gamma.lab.signals.v1", as_of=until.strftime("%Y-%m-%dT%H:%M:%SZ"), signals=entries)
    return dict(key=key, group=group, wire=wire, target=digest(["guide",GUIDES[label]])[:16],
                required={k for k,s in signals.items() if s["phase"] in ("baseline","incident")},
                sample=window, label=label, source_hashes=digests, input_sha256=digest(batch),
                incident_sha256=digest(incident))


def catalog():
    rows = [derive(group, batch) for group, batch in batches()]
    require(len(rows) == len({r["label"] for r in rows}) == len({r["key"] for r in rows}) == 59
            and sum(r["group"] == "E10" for r in rows) == 16, "incomplete catalogue")
    return rows
