"""Read-only unified local LAB status; no Docker socket exposure to GAMMA."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from time import monotonic
from e17_lab_status import status, docker
from runtime_payload import require

HERE = Path(__file__).resolve().parent
PORTS = {"gamma": 18080, "grafana": 3000, "prometheus": 9090,
         "alertmanager": 9093, "temporal-ui": 8080}
BUSINESS_PORTS = {"glpi": 80, "mattermost": 8065}
UNVERIFIED_ERRORS = (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError)


def console_url(cid, port):
    require(type(cid) is str and re.fullmatch(r"[a-f0-9]{64}", cid), "invalid running container identity")
    bound = docker("port", cid, str(port) + "/tcp")
    require(re.fullmatch(r"127\.0\.0\.1:[0-9]{1,5}", bound)
            and 1 <= int(bound.rsplit(":", 1)[1]) <= 65535, "invalid local console binding")
    return "http://" + bound


def collect_bound(root, project, *, base_status=None):
    """Return display data and private publication identity from one collection."""
    started = monotonic()
    observed_at = datetime.now(timezone.utc)
    from glpi_lab_lifecycle import PROFILES

    daemon = docker("info", "--format", "{{.ID}}")
    require(bool(daemon) and "\n" not in daemon, "unverified receiver daemon")
    base = (base_status or status)(root, project)
    result = {"classification": "V3_ENTERPRISE_LAB_STATUS_ONLY",
              "project": project, "source_sha": base["source_sha"],
              "modules": {}, "consoles": {}, "production_authorized": False,
              "functional_qualification": False}
    for module, state in base["modules"].items():
        result["modules"][module] = {"state": state}
    base_ready = base["base_ready"]
    gamma_id = None
    for name, port in PORTS.items():
        row = base["services"].get(name, {})
        if row.get("state") != "running" or row.get("image_matches") is not True:
            continue
        try:
            ids = docker("ps", "--no-trunc", "-q", "--filter", "label=com.docker.compose.project=" + project,
                         "--filter", "label=com.docker.compose.service=" + name).splitlines()
            cid = row.get("id")
            require(len(ids) == 1 and ids[0] == cid, "console changed after image verification")
            result["consoles"][name] = {"url": console_url(cid, port), "http_verified": False}
            if name == "gamma":
                gamma_id = cid
        except UNVERIFIED_ERRORS:
            if name == "gamma":
                base_ready = False
            result["modules"]["core" if name == "gamma" else "observability"] = {"state": "UNVERIFIED"}
    for module, port in BUSINESS_PORTS.items():
        child_project = project + "-" + module
        state = root / ("business-" + child_project)
        try:
            if not os.path.lexists(state):
                ids = docker("ps", "-aq", "--filter", "label=com.docker.compose.project=" + child_project)
                result["modules"][module] = {"state": "UNVERIFIED_RESOURCES" if ids else "NOT_ENABLED"}
                continue
            raw = subprocess.check_output([sys.executable, str(HERE / "glpi_lab_lifecycle.py"),
                   "status", str(root), project, "--module", module, "--authorized-lab"],
                   text=True, stderr=subprocess.PIPE, timeout=300)
            info = json.loads(raw)
            rows = info["services"]
            expected = "V3_" + module.upper() + "_LAB_LIFECYCLE"
            require(info.get("classification") == expected and info.get("operation") == "status"
                    and info.get("project") == child_project and info.get("http_verified") is False
                    and info.get("production_authorized") is False
                    and set(rows) == set(PROFILES[module]), "unverified business service inventory")
            running = all(row["state"] == "running" and row["health"] != "unhealthy" for row in rows.values())
            if running:
                url = console_url(rows[module]["id"], port)
                require(url == info["url"], "declared URL and live binding differ")
                result["consoles"][module] = {"url": url, "http_verified": False}
            result["modules"][module] = {"state": "RUNNING_UNVERIFIED_HTTP" if running else "NOT_READY",
                                        "service_count": len(rows)}
        except UNVERIFIED_ERRORS:
            result["modules"][module] = {"state": "UNVERIFIED"}
    require(docker("info", "--format", "{{.ID}}") == daemon, "receiver daemon changed")
    result["base_ready"] = base_ready
    return result, gamma_id, daemon, observed_at, started


def collect(root, project):
    # Keep transport identity private; JSON and HTML consumers use the same schema.
    return collect_bound(root, project)[0]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receiver", type=Path)
    p.add_argument("project")
    args = p.parse_args()
    try:
        result = collect(args.receiver.absolute(), args.project)
        print(json.dumps(result, indent=2, sort_keys=True))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        raise SystemExit("V3_ENTERPRISE_STATUS_REJECTED") from None
