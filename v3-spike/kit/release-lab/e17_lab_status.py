"""Read-only status of modular E17 LAB; never starts services."""
import argparse
from importlib import import_module
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from full_enterprise_producer_pins import (
    require,
)
from assemble import SERVICES
from oci_size_report import GROUPS
from runtime_payload import read_regular, safe_path, sha

def docker(*args):
    uid = os.getuid()
    socket = Path(f"/run/user/{uid}/docker.sock")
    st = socket.lstat()
    require(stat.S_ISSOCK(st.st_mode) and st.st_uid == uid, "local rootless socket required")
    env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"],
           "XDG_RUNTIME_DIR": str(socket.parent)}
    return subprocess.check_output(["docker", "--host", "unix://" + str(socket), *args],
                                   env=env, timeout=30, stderr=subprocess.PIPE, text=True).strip()

def status(root, project, *, v2_pins=None, v2_modules=False, common_pins=None, common_business=False):
    require(not common_business or common_pins is not None, "business pins required")
    require(common_pins is None or (v2_pins is None and (common_business or not v2_modules)), "ambiguous candidate or module scope")
    require(not v2_modules or v2_pins is not None or common_business, "explicit V2 pins required")
    require(os.getuid() != 0, "non-root LAB account required")
    require(re.fullmatch(r"v3-lab-[a-z0-9][a-z0-9-]{0,40}", project),
            "explicit LAB project required")
    info = root.stat()
    require(root.resolve() == root and stat.S_ISDIR(info.st_mode)
            and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700,
            "private receiver required")
    if common_pins is not None:
        from common_oci_cold_receiver import base_identity
        source_sha,expected=base_identity(*common_pins,business=common_business)
    else:
        from gamma_v2_base_identity import base_identity
        source_sha,expected=base_identity(Path(__file__).resolve().parents[3] /
            ".github/lab-pins/e17-named-ab91c2c9.json",v2_pins=v2_pins)
    require(not (root / "receiver-inbox").is_symlink(), "invalid inbox")
    signed, _, bom, _ = import_module("full-enterprise-cold-oci").admit(
        root, expected, source=source_sha, named_e17=True)
    require("name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"),
            "rootless daemon required")
    daemon = docker("info", "--format", "{{.ID}}")
    require(daemon != expected.producer_daemon, "producer daemon refused")
    state_dir = root / ("base-" + project)
    st = state_dir.lstat()
    require(state_dir.resolve() == state_dir and stat.S_ISDIR(st.st_mode)
            and st.st_uid == os.getuid() and stat.S_IMODE(st.st_mode) == 0o700,
            "private project state required")
    binding = state_dir / "binding.json"
    st = binding.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid()
            and stat.S_IMODE(st.st_mode) == 0o600, "private binding required")
    require(json.loads(read_regular(binding)) == {"project": project, "daemon": daemon,
            "source_sha": source_sha, "bom_sha256": expected.bom_sha}, "foreign binding")
    bundle = state_dir / "bundle"
    active = os.path.lexists(bundle / "compose.consoles.yml")
    require((v2_pins is None and common_pins is None) or v2_modules or not (active or os.path.lexists(bundle / "compose.n8n.yml")), "selected base only")
    roles = set(SERVICES)
    if active:
        from observability_preflight import inspect as inspect_overlay
        proof = inspect_overlay(root, v2_pins=v2_pins, common_pins=common_pins if common_business else None)
        for name, digest in {"compose.consoles.yml": proof["profile_sha256"], **proof["assets"]}.items():
            require(sha(read_regular(safe_path(bundle, name))) == digest, "local overlay changed")
        roles |= GROUPS["observability"]
    n8n_roles = {"n8n", "n8n-intake"}
    n8n_active = os.path.lexists(bundle / "compose.n8n.yml")
    if n8n_active:
        require(active and n8n_roles <= GROUPS["business"], "unexpected n8n profile")
        source = root / "receiver-inbox" / "bundle"
        raw = read_regular(safe_path(source, "console-distribution-manifest.json"))
        require(sha(raw) == signed["statement"]["support_manifest_sha256"], "support changed")
        files = json.loads(raw)["files"]
        for name in ("compose.n8n.yml", "n8n-incident-to-run.json"):
            require(sha(read_regular(safe_path(bundle, name)))[7:] == files[name],
                    "local n8n asset changed")
        roles |= n8n_roles
    ids = docker("container", "ls", "-aq", "--no-trunc", "--filter",
                 "label=com.docker.compose.project=" + project).splitlines()
    rows = {name: {"state": "ABSENT", "health": "UNKNOWN", "image_matches": False}
            for name in sorted(roles)}
    seen = set()
    for cid in ids:
        require(re.fullmatch(r"[a-f0-9]{64}", cid), "invalid container ID")
        row, = json.loads(docker("inspect", "--type", "container", cid))
        require(row["Id"] == cid, "inspect returned a foreign container ID")
        labels = row["Config"]["Labels"]
        name = labels.get("com.docker.compose.service")
        require(labels.get("com.docker.compose.project") == project
                and name in rows and name not in seen, "foreign or ambiguous service")
        seen.add(name)
        image = bom["images"][name]
        state = row["State"]
        rows[name] = {
            "id": cid,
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
    ready = all(rows[n]["state"] == "running" and rows[n]["health"] == "healthy"
                and rows[n]["image_matches"] for n in SERVICES)
    obs_running = active and all(rows[n]["state"] == "running" and rows[n]["image_matches"]
                                 for n in GROUPS["observability"])
    # The signed consoles have no uniform Docker healthcheck. Do not equate
    # process state with HTTP readiness; qualification must probe each console.
    module_status = {"core": "HEALTHY" if ready else "NOT_READY",
                     "observability": ("RUNNING_UNVERIFIED_HTTP" if obs_running else "NOT_READY")
                                      if active else "NOT_ENABLED"}
    n8n_running = n8n_active and all(rows[n]["state"] == "running"
                                     and rows[n]["image_matches"] for n in n8n_roles)
    module_status["n8n"] = ("RUNNING_UNVERIFIED_WORKFLOW" if n8n_running else "NOT_READY") if n8n_active else "NOT_ENABLED"
    return {"classification": "V3_E17_BASE_STATUS_ONLY", "source_sha": source_sha,
            "project": project, "services": rows, "base_ready": ready,
            "modules": module_status, "observability_enabled": active,
            "observability_processes_running": obs_running, "http_readiness_checked": False,
            "n8n_enabled": n8n_active, "n8n_processes_running": n8n_running,
            "n8n_workflow_verified": False,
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
    raise SystemExit(0 if result["base_ready"] and (not result["observability_enabled"]
                         or result["observability_processes_running"])
                         and (not result["n8n_enabled"] or result["n8n_processes_running"]) else 1)

if __name__ == "__main__":
    main()
