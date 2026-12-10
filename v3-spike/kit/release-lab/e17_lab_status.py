"""Read-only status of the nine-service E17 LAB base; never starts services."""
import argparse
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from types import SimpleNamespace
from full_enterprise_producer_pins import (
    NAMED_SOURCE, RETAINED_NAMED_PINS_SHA256, read_json, require,
)
from assemble import SERVICES

def docker(*args):
    return subprocess.check_output(["docker", *args], timeout=30,
                                   stderr=subprocess.PIPE, text=True).strip()

def status(root, project):
    require(os.getuid() != 0, "non-root LAB account required")
    require(re.fullmatch(r"v3-lab-[a-z0-9][a-z0-9-]{0,40}", project),
            "explicit LAB project required")
    info = root.stat()
    require(root.resolve() == root and stat.S_ISDIR(info.st_mode)
            and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700,
            "private receiver required")
    pins = read_json(Path(__file__).resolve().parents[3] /
                     ".github/lab-pins/e17-named-ab91c2c9.json")
    canonical = json.dumps(pins, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    require(hashlib.sha256(canonical.encode()).hexdigest() == RETAINED_NAMED_PINS_SHA256,
            "unreviewed delivery pins")
    require(not (root / "receiver-inbox").is_symlink(), "invalid inbox")
    expected = SimpleNamespace(key_sha=pins["public_der_sha256"],
                               producer_daemon=pins["producer_daemon_id"],
                               bom_sha=pins["bom_sha256"], archive_sha=pins["content_tar_sha256"])
    _, _, bom, _ = import_module("full-enterprise-cold-oci").admit(
        root, expected, source=NAMED_SOURCE, named_e17=True)
    require("name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"),
            "rootless daemon required")
    daemon = docker("info", "--format", "{{.ID}}")
    require(daemon != expected.producer_daemon, "producer daemon refused")
    ids = docker("container", "ls", "-aq", "--filter",
                 "label=com.docker.compose.project=" + project).splitlines()
    rows = {name: {"state": "ABSENT", "health": "UNKNOWN", "image_matches": False}
            for name in SERVICES}
    seen = set()
    for cid in ids:
        require(re.fullmatch(r"[a-f0-9]{12,64}", cid), "invalid container ID")
        row, = json.loads(docker("inspect", "--type", "container", cid))
        labels = row["Config"]["Labels"]
        name = labels.get("com.docker.compose.service")
        require(labels.get("com.docker.compose.project") == project
                and name in rows and name not in seen, "foreign or ambiguous service")
        seen.add(name)
        image = bom["images"][name]
        state = row["State"]
        rows[name] = {
            "state": state["Status"] if state["Status"] in
                     ("created", "running", "paused", "restarting", "removing", "exited", "dead")
                     else "UNKNOWN",
            "health": state.get("Health", {}).get("Status", "UNKNOWN")
                      if state.get("Health", {}).get("Status") in ("healthy", "unhealthy", "starting")
                      else "UNKNOWN",
            "image_matches": row["Config"]["Image"] == image["reference"]
                             and row["Image"] == image["engine_image_id"],
        }
    require(docker("info", "--format", "{{.ID}}") == daemon, "daemon changed")
    ready = all(r["state"] == "running" and r["health"] == "healthy"
                and r["image_matches"] for r in rows.values())
    return {"classification": "V3_E17_BASE_STATUS_ONLY", "source_sha": NAMED_SOURCE,
            "project": project, "services": rows, "base_ready": ready,
            "runtime_qualified": False, "production_authorized": False}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receiver", type=Path)
    parser.add_argument("project")
    args = parser.parse_args()
    try:
        result = status(args.receiver.absolute(), args.project)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        raise SystemExit("V3_E17_BASE_STATUS_REJECTED") from None
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["base_ready"] else 1)

if __name__ == "__main__":
    main()
