"""Read-only unified local LAB status; no Docker socket exposure to GAMMA."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from e17_lab_status import status, docker
from runtime_payload import require

HERE = Path(__file__).resolve().parent
PORTS = {"gamma": 18080, "grafana": 3000, "prometheus": 9090,
         "alertmanager": 9093, "temporal-ui": 8080}
def collect(root, project):
    base = status(root, project)
    result = {"classification": "V3_ENTERPRISE_LAB_STATUS_ONLY",
              "project": project, "source_sha": base["source_sha"],
              "modules": {}, "consoles": {}, "production_authorized": False,
              "functional_qualification": False}
    for module, state in base["modules"].items():
        result["modules"][module] = {"state": state}
    for name, port in PORTS.items():
        row = base["services"].get(name, {})
        if row.get("state") != "running" or not row.get("image_matches"):
            continue
        ids = docker("ps", "-q", "--filter", "label=com.docker.compose.project=" + project,
                     "--filter", "label=com.docker.compose.service=" + name).splitlines()
        require(len(ids) == 1, "ambiguous console")
        bound = docker("port", ids[0], str(port) + "/tcp")
        require(re.fullmatch(r"127\.0\.0\.1:[0-9]{1,5}", bound), "nonlocal console port")
        result["consoles"][name] = {"url": "http://" + bound, "http_verified": False}
    for module in ("glpi", "mattermost"):
        state = root / ("business-" + project + "-" + module)
        if not os.path.lexists(state):
            ids = docker("ps", "-aq", "--filter",
                         "label=com.docker.compose.project=" + project + "-" + module)
            result["modules"][module] = {"state": "UNVERIFIED_RESOURCES" if ids else "NOT_ENABLED"}
            continue
        try:
            raw = subprocess.check_output([sys.executable, str(HERE / "glpi_lab_lifecycle.py"),
                   "status", str(root), project, "--module", module, "--authorized-lab"],
                   text=True, stderr=subprocess.PIPE, timeout=300)
            info = json.loads(raw)
            rows = info["services"]
            running = all(row["state"] == "running" and row["health"] != "unhealthy"
                          for row in rows.values())
            result["modules"][module] = {"state": "RUNNING_UNVERIFIED_HTTP" if running else "NOT_READY",
                                        "service_count": len(rows)}
            if running:
                require(re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", info["url"]), "nonlocal business URL")
                result["consoles"][module] = {"url": info["url"], "http_verified": False}
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            result["modules"][module] = {"state": "UNVERIFIED"}
    result["base_ready"] = base["base_ready"]
    return result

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
