"""No-incident runtime check for the signed V2 observability add-on in C's CI."""
import argparse
import base64
import json
import os
from pathlib import Path
import subprocess
from time import monotonic, sleep
from types import SimpleNamespace
from urllib.error import URLError
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request

from assemble import SERVICES
from bind_gamma_v2_status_acceptance import pinned_document, read_json
from cold_gamma_v2_receiver import COLD, RECEIVER_BRANCH
from e17_base_lifecycle import operate
from e17_lab_status import docker
from observability_preflight import inspect
from oci_transport import require
from runtime_payload import read_regular
from verify_gamma_status_v2_transport import IDENTITY

PROJECT = "v3-lab-obs-v2"
TARGETS = {"v3-core", "v3-twin", "v3-evidence", "v3-policy", "v3-worker"}
PORTS = {"alertmanager": 9093, "grafana": 3000, "prometheus": 9090, "temporal-ui": 8080}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def get(port, endpoint, auth=None):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    headers = {"Authorization": auth} if auth else {}
    req = Request(f"http://127.0.0.1:{port}{endpoint}", headers=headers)
    with opener.open(req, timeout=4) as response:
        require(response.status == 200, "unexpected response status")
        return json.loads(response.read(1024 * 1024))


def snapshot(images, expected, daemon):
    require(docker("info", "--format", "{{.ID}}") == daemon, "receiver changed")
    result = {}
    for cid in docker("container", "ls", "-aq", "--filter",
                      f"label=com.docker.compose.project={PROJECT}").splitlines():
        row, = json.loads(docker("inspect", "--type", "container", cid))
        labels = row["Config"]["Labels"]
        name = labels["com.docker.compose.service"]
        require(labels["com.docker.compose.project"] == PROJECT and name in expected
                and name not in result and row["State"]["Running"] is True
                and row["Image"] == images[name]["engine_image_id"]
                and row["Config"]["Image"] == images[name]["reference"], "foreign or inactive service")
        exposed = {k: v for k, v in (row["NetworkSettings"]["Ports"] or {}).items() if v}
        port = None
        if name in PORTS or name == "gamma":
            internal = PORTS[name] if name != "gamma" else 8080
            if name == "gamma":
                require(len(exposed) == 1, "unexpected GAMMA ports")
                address, = next(iter(exposed.values()))
            else:
                require(set(exposed) == {f"{internal}/tcp"}, "foreign observability port")
                address, = exposed[f"{internal}/tcp"]
            require(address["HostIp"] == "127.0.0.1" and address["HostPort"].isdigit(),
                    "non-loopback publish")
            port = int(address["HostPort"])
            require(1 <= port <= 65535 and (name != "gamma" or port == 18080), "invalid bound port")
        else:
            require(not exposed, "unexpected base port")
        result[name] = (cid, port)
    require(set(result) == expected, "incomplete project")
    return result


def signals(prom, grafana, auth):
    deadline = monotonic() + 100
    while monotonic() < deadline:
        try:
            targets = get(prom, "/api/v1/targets?state=active")["data"]["activeTargets"]
            jobs = {row["labels"]["job"]: row["health"] for row in targets}
            health = get(grafana, "/api/health")
            datasource = get(grafana, "/api/datasources/uid/v3-lab-prometheus/health", auth)
            if (len(targets) == len(TARGETS) and set(jobs) == TARGETS and set(jobs.values()) == {"up"}
                    and health["database"] == "ok" and datasource["status"] == "OK"):
                return jobs
        except (URLError, OSError, ValueError, KeyError):
            pass
        sleep(3)
    raise ValueError("Grafana, datasource, or five scrape targets not ready")


def run(pins_path, *, common_pins=None):
    from common_oci_cold_receiver import BUSINESS_BRANCH, IDENTITY as COMMON, exact_pins
    branch,identity=(BUSINESS_BRANCH,COMMON) if common_pins else (RECEIVER_BRANCH,IDENTITY)
    root = COLD.ROOT
    require(os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.getenv("GITHUB_REPOSITORY") == "alimtalbi-ata/aiops"
            and os.getenv("GITHUB_REF_NAME") == branch and os.getenv("GITHUB_RUN_ATTEMPT") == "1"
            and subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, timeout=10).strip()
            == os.getenv("GITHUB_SHA") and os.getenv("V3_ROOT") == str(root), "exact C job required")
    pins = exact_pins(*common_pins)[0] if common_pins else pinned_document(pins_path)
    cold = read_json(root / "full-receiver-proof/receipt.json")
    images = read_json(root / "full-receiver-proof/cold-images.json")
    daemon = docker("info", "--format", "{{.ID}}")
    require(cold["source_sha"] == identity[0] == pins["source_sha"] and cold["producer_run"] == identity[1]
            and cold["bom_sha256"] == pins["bom_sha256"] and cold["receiver_daemon"] == daemon
            and cold["application_containers_started"] == 0 and cold["signature_verified"] is True
            and cold["images"] == cold["restored_manifests"] == len(images) == 24
            and docker("info", "--format", "{{.DockerRootDir}}") == str(root / "docker-data"),
            "foreign cold restore")
    pre = inspect(root, v2_pins=None if common_pins else pins_path,common_pins=common_pins)
    require(set(pre["services"]) == set(PORTS), "foreign overlay services")
    def lifecycle(op):
        operate(SimpleNamespace(operation=op, receiver=root, project=PROJECT),
                v2_pins=None if common_pins else pins_path, v2_observability=True,
                common_pins=common_pins,common_business=common_pins is not None)
    base = set(SERVICES)
    lifecycle("install")
    before = snapshot(images, base, daemon)
    lifecycle("enable-observability")
    after = snapshot(images, base | set(PORTS), daemon)
    require(all(before[n] == after[n] for n in base), "existing base recreated")
    line = read_regular(root / f"base-{PROJECT}/observability.env", 1024).decode().strip()
    key, _, pwd = line.partition("=")
    require(key == "V3_GRAFANA_PASSWORD" and len(pwd) == 64, "invalid LAB credential")
    auth = "Basic " + base64.b64encode(("admin:" + pwd).encode()).decode()
    jobs = signals(after["prometheus"][1], after["grafana"][1], auth)
    require(after == snapshot(images, base | set(PORTS), daemon), "project identity changed")
    out = {"classification": "V3_SIGNED_OBSERVABILITY_READINESS_ONLY", "source_sha": identity[0],
           "profile_sha256": pre["profile_sha256"], "receiver_daemon": daemon,
           "base_containers_preserved": len(base), "services": sorted(PORTS),
           "scrape_targets": jobs, "grafana_health": "ok", "grafana_datasource_health": "OK",
           "incident_replayed": False, "incident_curves_verified": False, "production_authorized": False}
    with (root / "gamma-v2-observability-receipt.json").open("x") as f:
        json.dump(out, f, sort_keys=True, indent=2)
    print(json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pins", type=Path)
    p.add_argument("--authorized-lab", action="store_true", required=True)
    a = p.parse_args()
    os.umask(0o077)
    run(a.pins)
