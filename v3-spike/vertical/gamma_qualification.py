"""Generate a read-only LAB snapshot from the same paired and SQL campaigns."""
import json
import os
import re
from test_enterprise_comparison import campaign, supported, SRE_SCOPE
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
        if r["scenario"] in SRE_SCOPE:
            rows[-1]["sre_only"] = True
    hr = list(campaign(scope="HR"))
    return dict(hr_controls=hr, hr_evidence=sre_evidence(hr, hr=True),
                format="GAMMA-LAB-1", sha=sha, rows=rows, sql=list(sql_campaign()),
                sre_evidence=sre_evidence(rows))


if __name__ == "__main__":
    print(json.dumps(snapshot(os.environ["GITHUB_SHA"]), ensure_ascii=False, sort_keys=True))
