"""Populate the LAB image cache by digest. Never recreate application containers."""
import argparse
import http.client
import json
from pathlib import Path
import re
import subprocess
import sys
import time

from gamma_v2_upgrade_inventory import enterprise
from gamma_v2_upgrade_plan import admitted, base_identity, CHANGED_ACTIVE, PINS
from gamma_v2_upgrade_restore import docker
from oci_import import restore
from oci_transport import verify

REGISTRY = "docker.io/library/registry@sha256:a3d8aaa63ed8681a604f1dea0aa03f100d5895b6a58ace528858a7b332415373"
PORT = 15080

def content_root(target):
    candidates = [p.parent for p in target.parent.rglob("image-bom.json")
                  if (p.parent / "blobs").is_dir() and p.absolute() == p.resolve()]
    if len(candidates) != 1:
        raise ValueError("expected one extracted OCI layout under " + str(target.parent))
    return candidates[0]

def ready(cid):
    for _ in range(30):
        info, = json.loads(docker("inspect", cid))
        ports = info["NetworkSettings"]["Ports"]
        if not info["State"]["Running"] or ports != {
                "5000/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(PORT)}]}:
            raise ValueError("unexpected registry state or port binding")
        conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=2)
        try:
            conn.request("GET", "/v2/")
            if conn.getresponse().status == 200:
                return
        except (OSError, http.client.HTTPException):
            pass
        finally:
            conn.close()
        time.sleep(1)
    raise ValueError("temporary registry unavailable")

def check_image(row):
    ref = row["reference"]
    info, = json.loads(docker("image", "inspect", ref))
    if (info["Id"] != row["engine_image_id"] or ref not in (info["RepoDigests"] or [])
            or (info["Os"], info["Architecture"]) != ("linux", "amd64")):
        raise ValueError("local image mismatch: " + ref)

def stage(root, digest, images):
    print("Checking OCI content", flush=True)
    verify(root, digest)
    cid = docker("run", "-d", "--pull=never", "--label", "aiops.gamma-stage=true",
                 "-p", "127.0.0.1:15080:5000", REGISTRY)
    if not re.fullmatch("[a-f0-9]{64}", cid):
        raise ValueError("invalid temporary registry ID")
    print("Temporary registry", cid[:12], flush=True)
    try:
        ready(cid)
        print("Restoring signed manifests to temporary registry", flush=True)
        receipt = restore(root, digest, port=PORT)
        if receipt["manifests"] != {k: v["manifest_digest"] for k, v in images.items()}:
            raise ValueError("registry manifest mismatch")
        for role in sorted(CHANGED_ACTIVE):
            row = images[role]
            docker("pull", "--platform=linux/amd64", row["reference"])
            check_image(row)
            print("PASS", role, flush=True)
    finally:
        docker("rm", "-fv", cid)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path)
    parser.add_argument("project")
    parser.add_argument("target", type=Path)
    parser.add_argument("--authorized-lab", action="store_true", required=True)
    args = parser.parse_args()
    tool = Path(__file__).with_name("gamma_v2_upgrade_preflight.py")
    report = json.loads(subprocess.check_output(
        [sys.executable, str(tool), str(args.current), str(args.target), args.project]))
    before = report["snapshot"]
    pins = PINS / "gamma-status-v2-8fd050c6.json"
    _, expected = base_identity(PINS / "e17-named-ab91c2c9.json", v2_pins=pins)
    source, images = admitted(args.target, pins)
    if (source != report["target"] or before["daemon"] == expected.producer_daemon
            or set(report["active_changes"]) != CHANGED_ACTIVE):
        raise ValueError("unexpected target or receiver")
    stage(content_root(args.target), expected.bom_sha, images)
    if enterprise(args.project) != before:
        raise ValueError("live inventory changed during import")
    for role in sorted(CHANGED_ACTIVE):
        check_image(images[role])
    print(json.dumps(dict(target=source, staged=sorted(CHANGED_ACTIVE),
                          live_inventory_unchanged=True, rollback_images_available=True,
                          migration_authorized=False, production_authorized=False)))

if __name__ == "__main__":
    try:
        main()
    except subprocess.SubprocessError as exc:
        sys.exit("Stage failed during " + str(exc.cmd[3:5]) + ". Check the live inventory before retrying.")
