"""Generate a read-only LAB snapshot from the same paired and SQL campaigns."""
import json
import os
import re
from test_enterprise_comparison import campaign, supported
from test_gamma_sql_guidance import campaign as sql_campaign


def sre_evidence(rows):
    """Score only deterministic controls with a declared expectation."""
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
                c["signal_refs"] and any(c["possible_paths"].values())
                and supported(c, row["citations"]) for c in checks)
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
    for r in campaign():
        if r["advisory"] is not None:
            raise ValueError("offline only")
        rows.append({k: r[k] for k in (
            "scenario", "variant", "input_sha256", "projection_sha256", "topology_sha256",
            "expected_alerts", "alerts", "legacy_alerts", "expected_checks", "checks",
            "citations", "guidance_match", "check_match", "detection_match", "root_cause")})
    return dict(format="GAMMA-LAB-1", sha=sha, rows=rows, sql=list(sql_campaign()),
                sre_evidence=sre_evidence(rows))


if __name__ == "__main__":
    print(json.dumps(snapshot(os.environ["GITHUB_SHA"]), ensure_ascii=False, sort_keys=True))
