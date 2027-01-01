"""Generate a read-only LAB snapshot from the same paired and SQL campaigns."""
import json
import os
import re
from test_enterprise_comparison import campaign, supported, SRE_SCOPE, OUTSIDE, SERVICE
from test_gamma_sql_guidance import campaign as sql_campaign


def sre_evidence(rows, *, hr=False):
    """Score only deterministic controls with a declared expectation."""
    from enterprise_correlation import dependency_path
    from test_enterprise_datacenter_scenarios import graph
    from gamma_lab_guides import scoped_guidance
    twin = graph()
    apps = ("HR",) if hr else ("PAY", "CRM")
    references = {doc["id"]: doc for doc in scoped_guidance()[1]}

    def bound(check, row):
        paths = {}
        for app in apps:
            node = "NODE-CI-ENT-APP-" + app
            path = dependency_path(twin, node, check["resource"])
            if path:
                paths[node] = path
        if not paths or paths != check["possible_paths"]:
            return False
        if row["scenario"] in SRE_SCOPE:
            doc = references["LAB-CHECK-" + row["scenario"]]
            ref = (check["resource"], doc["id"], doc["version"], doc["sha256"])
            if check["resource"] not in doc["scope"] or ref not in map(tuple, row["citations"]):
                return False
        return supported(check, row["citations"], row["scenario"])

    def context_matches(row):
        from blind_enterprise_lab import catalog, observation
        from enterprise_context import digest
        cases = {c[0]: c for c in catalog()}
        name, variant = row["scenario"], row["variant"]
        case = cases[name]
        timeout = cases["CRM_TIMEOUT"]
        anchor = observation(timeout, timeout[5])
        if name == "CRM_TIMEOUT":
            anchor.update(metric="http_error_rate", value=41)
        normal, fault = observation(case, case[4]), observation(case, case[5])
        samples = {"fault": [fault], "duplicate": [fault, fault], "normal": [normal],
                   "conflict": [normal, fault], "stale": [observation(case, case[5], 1)]}[variant]
        legacy = name not in {"BACKUP_FAILURE", "OBJECT_STORAGE_ERRORS"}
        state = {"normal": "WITHIN_MODELED_RANGE" if legacy else "BELOW_REVIEW_THRESHOLD",
                 "conflict": "CONFLICTING_SAMPLES", "stale": "NO_CURRENT_SAMPLE"}.get(
                     variant, "UNCORROBORATED_MODELED_ALERT" if legacy else "UNCORROBORATED_ALERT")
        review = dict(resource=case[1], metric=case[2], latest_tick=samples[0]["tick"],
                      samples=sorted({digest(x) for x in samples}), anchor=digest(anchor), state=state)
        if (row.get("review") != review or digest([anchor, *samples]) != row["input_sha256"]
                or row["topology_sha256"] != digest([twin.nodes, sorted(twin.edges)])):
            return False
        if name in OUTSIDE:
            return (row["expected_checks"] == [] and not row["citations"]
                    and not any(dependency_path(twin, "NODE-CI-ENT-APP-"+app, case[1]) for app in apps))
        if variant not in ("fault", "duplicate"):
            return row["expected_checks"] == [] and not row["citations"]
        refs = [{"event_id": "model-sample-"+h, "sha256": h}
                for h in [review["anchor"], *review["samples"]]]
        return (list(map(list, row["expected_checks"])) == [[case[1], case[2], "SERVICE"]]
                and len(row["checks"]) == 1 and row["checks"][0]["signal_refs"] == refs
                and row["checks"][0]["next_check"] == references["LAB-CHECK-"+name]["text"])

    seen, inputs = set(), set()
    groups = {name: {"total": 0, "matched": 0} for name in
              ("recommend", "withhold", "conflict", "stale")}
    failures = []
    unscored = 0
    for row in rows:
        identity = (row["scenario"], row["variant"])
        key = row["input_sha256"]
        if identity in seen or key in inputs or row["root_cause"] != "UNKNOWN":
            raise ValueError("duplicate or unsafe SRE control")
        seen.add(identity)
        inputs.add(key)
        expected = row["expected_checks"]
        if expected is None:
            unscored += 1
            continue
        checks = row["checks"]
        observed = [[c["resource"], c["metric"], c["family"]] for c in checks]
        detected = set(map(tuple, row["legacy_alerts"] + row["alerts"]))
        ok = (detected == set(map(tuple, row["expected_alerts"]))
              and row["detection_match"] is True and row["check_match"] is True
              and observed == list(map(list, expected)))
        if row["scenario"] in OUTSIDE | SERVICE:
            ok = ok and context_matches(row)
        buckets = ["recommend" if expected else "withhold"]
        if expected:
            ok = ok and row["guidance_match"] is True and all(
                c["signal_refs"] and bound(c, row) for c in checks)
        elif row["variant"] in ("conflict", "stale"):
            buckets.append(row["variant"])
        for name in buckets:
            groups[name]["total"] += 1
            groups[name]["matched"] += int(ok)
        if not ok:
            failures.append(key)
    return dict(scope="DETERMINISTIC_LAB", groups=groups, unscored=unscored,
                failed_inputs=failures, production_authorized=False)


def incident_chains(rows, hr, *, tick=1):
    """Join two distinct modeled windows by scenario, asset, metric and value."""
    from enterprise_context import digest, normalize
    from enterprise_correlation import dependency_path
    from enterprise_observation_correlation import correlate_observations
    from enterprise_datacenter_scenarios import batch, SCENARIOS
    from enterprise_catalog_v2 import batch as kubernetes
    from blind_enterprise_lab import catalog, observation
    from ingestion_demo import ingest
    from test_enterprise_datacenter_scenarios import graph
    twin = graph()
    topology = digest([twin.nodes, sorted(twin.edges)])
    cases = {c[0]: c for c in catalog()}
    generators = {c[0]: batch for c in SCENARIOS}
    generators.update(K8S_CAPACITY=kubernetes, POD_CRASH_LOOP=kubernetes)
    chains = {}
    for name, generate in generators.items():
        case = cases[name]
        asset, metric, unit, nominal, abnormal = case[1:6]
        row, = [r for r in rows + hr if r["scenario"] == name and r["variant"] == "fault" and r["checks"]]
        check, = row["checks"]
        paths = {}
        for app in (("HR",) if row in hr else ("CRM", "PAY")):
            node = "NODE-CI-ENT-APP-" + app
            path = dependency_path(twin, node, asset)
            if path:
                paths[node] = path
        review = correlate_observations([observation(case, abnormal)], twin, through_tick=2)
        assessment, = [x for x in review["detection_review"]["assessments"]
                       if (x["resource"], x["metric"]) == (asset, metric)]
        if (row["topology_sha256"] != topology or not paths or check["possible_paths"] != paths
                or (check["resource"], check["metric"]) != (asset, metric)
                or check["signal_refs"] != assessment["signal_refs"]
                or assessment["disposition"] != "UNCORROBORATED_ALERT"
                or row["guidance_match"] is not True or row["root_cause"] != "UNKNOWN"):
            raise ValueError("SRE and Twin mismatch: " + name)
        records = generate(name, tick, "2026-01-01T10:00:00Z")
        phases = ("baseline", "incident", "log", "event")
        if len(records) != 4:
            raise ValueError("incomplete incident window")
        for record, phase, value in zip(records, phases, (nominal, abnormal, None, None)):
            meta = record["enterprise"]
            item = meta["scenario"]
            kind = "metric" if phase in phases[:2] else phase
            if (record["resource"] != asset or record["kind"] != kind or
                    (item["scenario_id"], item["phase"], item["metric"], item["unit"], item["value"])
                    != (name, phase, metric, unit, value)
                    or (kind != "metric" and not meta.get("message", "").strip())):
                raise ValueError("inconsistent modeled phase: " + name)
            twin.validate_signal(asset, normalize(meta, kind))
        incident, = ingest(records)["incidents"]
        signals = incident["evidence"]
        if len(signals) != 4 or {x["event_id"] for x in signals} != {x["id"] for x in records}:
            raise ValueError("lost incident evidence")
        # Local handles only, never persisted Core receipts.
        key = digest(records)
        refs = [dict(evidence_id="E-"+digest(sig)[:24], payload_hash=digest(sig)) for sig in signals]
        details = dict(root=asset, run_id="RUN-"+key[:16].upper(), policy="DENY",
                       production_authorized=False, evidence=refs,
                       verified_signals=[dict(ref, signal=sig) for ref, sig in zip(refs, signals)])
        run = dict(run_id=details["run_id"], incident_id=incident["id"])
        binding, = twin.project(details, run)["scenario_bindings"]
        if (binding["state"] != "COMPLETE_MODELED_WINDOW" or binding["scenario_id"] != name
                or binding["measurement_performed"] or binding["observed_outage_established"]
                or binding["production_authorized"] or [p["phase"] for p in binding["phases"]] != list(phases)
                or {p["payload_hash"] for p in binding["phases"]} != {r["payload_hash"] for r in refs}):
            raise ValueError("invalid Twin incident binding")
        chains[name] = dict(messages={x["kind"]: x["enterprise"]["message"] for x in records[2:]},
                            asset=asset, metric=metric, batch_sha256=key, input_sha256=row["input_sha256"],
                            binding_sha256=binding["binding_sha256"], topology_sha256=topology,
                            phases={p["phase"]: p["payload_hash"] for p in binding["phases"]})
    return dict(scope="OFFLINE_MODELED_WINDOWS", cases=chains, production_authorized=False,
                inference_performed=False, operational_decision="DENY")


# Expected links refer to scenario names only in the qualification harness.
# Production correlation receives normalized observations and the Twin.
CASCADE_CASES = {
    "power_heat": (("SITE_POWER_LOSS", 0), ("COOLING_FAILURE", 0), ("ESXI_HOST_DOWN", 15)),
    "san_dual": (("SAN_CONTROLLER_DOWN", 0), ("SAN_FABRIC_FAULT", 5), ("SAN_MULTIPATH_DEGRADED", 20)),
    "nas_node": (("NAS_NODE_FAILURE", 0), ("NAS_PROTOCOL_UNAVAILABLE", 12)),
    "object_api": (("OBJECT_API_ERRORS", 0), ("OBJECT_REPLICATION_LAG", 30)),
    "simultaneous": (("NAS_NODE_FAILURE", 0), ("NAS_LATENCY", 0)),
    "reverse": (("SAN_MULTIPATH_DEGRADED", 0), ("SAN_FABRIC_FAULT", 15)),
    "access_denied": (("OBJECT_AUTH_FAILURE", 0), ("OBJECT_REPLICATION_LAG", 15)),
    "independent": (("SITE_POWER_LOSS", 0), ("NOVA_COMPUTE_DOWN", 10)),
    "network": (("FIREWALL_SESSION_FULL", 0), ("LB_SATURATION", 18)),
    "shared_app": (("NEUTRON_NETWORK_FAILURE", 0), ("NOVA_COMPUTE_DOWN", 10)),
    "power_chain": (("SITE_POWER_LOSS", 0), ("UPS_ON_BATTERY", 8), ("ESXI_HOST_DOWN", 25)),
}


def cascade_evidence():
    from datetime import datetime, timedelta
    from enterprise_context import digest
    from enterprise_correlation import preview
    from enterprise_datacenter_scenarios import batch
    from test_enterprise_datacenter_scenarios import graph
    twin = graph()
    results = {}
    for key, sequence in CASCADE_CASES.items():
        records, names = [], {}
        for name, offset in sequence:
            at = datetime(2026, 1, 1, 10) + timedelta(seconds=offset)
            part = batch(name, 1, at.strftime("%Y-%m-%dT%H:%M:%SZ"))
            names[part[0]["resource"]] = name
            records.extend(part)
        report = preview(records, twin)
        reviews = report.get("cascade_reviews", []) + report.get("storage_reviews", [])
        if (len(reviews) != len(sequence) or report["unique"] != len(records)
                or report["causality_established"] or report["operational_decision"] != "DENY"):
            raise ValueError("invalid cascade review")
        by_name = {names[r["resource"]]: r for r in reviews}
        timeline = []
        for name, offset in sequence:
            review = by_name[name]
            if review["indicator"] == "UNKNOWN" or review["production_authorized"] or review["causality_established"]:
                raise ValueError("unsafe cascade result")
            links = []
            for link in review["upstream_candidates"]:
                source = names[link["resource"]]
                signal = by_name[source]["evidence"][-1]
                if (link["sha256"], link["evidence_id"]) != (signal["sha256"], signal["event_id"]):
                    raise ValueError("unbound upstream evidence")
                links.append(dict(scenario=source, gap=link["gap_seconds"], path=link["dependency_path"],
                                  source_sha256=signal["sha256"]))
            timeline.append(dict(scenario=name, seconds=offset, priority=review["check_priority"],
                                 structure=review["upstream_structure"],
                                 signal_sha256=review["evidence"][-1]["sha256"], upstream=links))
        results[key] = dict(timeline=timeline, batch_sha256=digest(records))
    return dict(cases=results, version=2, root_cause="UNKNOWN", causality_established=False,
                production_authorized=False, operational_decision="DENY")


def snapshot(sha):
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("checked out revision required")
    rows = []
    for r in campaign(scope="ROOT"):
        if r["advisory"] is not None:
            raise ValueError("offline only")
        rows.append({k: r[k] for k in (
            "scenario", "variant", "input_sha256", "projection_sha256", "topology_sha256",
            "expected_alerts", "alerts", "legacy_alerts", "expected_checks", "checks",
            "citations", "guidance_match", "check_match", "detection_match", "root_cause")})
        if r["scenario"] in OUTSIDE | SERVICE:
            rows[-1]["review"] = r["review"]
        if r["scenario"] in SRE_SCOPE:
            rows[-1]["sre_only"] = True
    hr = list(campaign(scope="HR"))
    return dict(cascades=cascade_evidence(), incident_chains=incident_chains(rows, hr), hr_controls=hr, hr_evidence=sre_evidence(hr, hr=True),
                format="GAMMA-LAB-1", sha=sha, rows=rows, sql=list(sql_campaign()),
                sre_evidence=sre_evidence(rows))


if __name__ == "__main__":
    print(json.dumps(snapshot(os.environ["GITHUB_SHA"]), ensure_ascii=False, sort_keys=True))
