"""Generate a read-only LAB snapshot from the same paired and SQL campaigns."""
import json
import os
import re
from test_enterprise_comparison import campaign
from test_gamma_sql_guidance import campaign as sql_campaign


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
    return dict(format="GAMMA-LAB-1", sha=sha, rows=rows, sql=list(sql_campaign()))


if __name__ == "__main__":
    print(json.dumps(snapshot(os.environ["GITHUB_SHA"]), ensure_ascii=False, sort_keys=True))
