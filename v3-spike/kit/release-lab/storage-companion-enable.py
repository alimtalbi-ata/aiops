#!/usr/bin/env python3
"""Activate one Storage module on the local rootless LAB engine."""
import argparse
import importlib.util
import json
import os
import pathlib
import re
import secrets
import stat
import subprocess
import sys

KIT = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("storage_compose", KIT / "storage-companion-compose.py")
compose = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compose)

def rootless():
    uid = os.getuid()
    socket = pathlib.Path("/run/user") / str(uid) / "docker.sock"
    if uid == 0 or socket.is_symlink() or not stat.S_ISSOCK(socket.stat().st_mode) or socket.stat().st_uid != uid:
        raise ValueError("owned local rootless socket required")
    os.environ.pop("DOCKER_CONTEXT", None)
    os.environ["DOCKER_HOST"] = "unix://" + str(socket)
    options = json.loads(compose.storage.docker("info", "--format", "{{json .SecurityOptions}}"))
    if "name=rootless" not in options:
        raise ValueError("rootless daemon required")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive_directory", type=pathlib.Path)
    p.add_argument("destination", type=pathlib.Path)
    p.add_argument("project")
    p.add_argument("module", choices=compose.MODULES)
    p.add_argument("--source", required=True)
    p.add_argument("--manifest-sha256", required=True)
    p.add_argument("--authorized-lab", required=True, action="store_true")
    args = p.parse_args()
    os.umask(0o077)
    if not re.fullmatch(r"v3-lab-[a-z0-9][a-z0-9-]{0,40}", args.project):
        raise ValueError("invalid LAB project")
    if args.destination.exists() or args.destination.is_symlink():
        raise ValueError("fresh module destination required")
    rootless()
    project = args.project + "-storage-" + args.module
    label = "label=com.docker.compose.project=" + project
    for cmd in (("ps", "-aq"), ("network", "ls", "-q"), ("volume", "ls", "-q")):
        if compose.storage.docker(*cmd, "--filter", label).strip():
            raise ValueError("module project already exists")
    _, images = compose.storage.validate(args.archive_directory, args.source, args.manifest_sha256)
    subprocess.run([sys.executable, str(KIT / "storage-companion-import.py"),
                    str(args.archive_directory), "--source", args.source,
                    "--manifest-sha256", args.manifest_sha256,
                    "--authorized-lab", "--import-images"], check=True)
    compose.materialize(args.module, args.source, images, args.destination)
    if args.module == "san":
        secret_dir = args.destination / ".secrets"
        secret_dir.mkdir(mode=0o700)
        for name in ("sim_observer", "sim_controller", "mock_api_reader"):
            path = secret_dir / name
            path.write_text(secrets.token_hex(32) + "\n")
            path.chmod(0o444)
    cmd = ["docker", "compose", "-p", project, "-f", str(args.destination / "compose.json")]
    # Preserve the prepared directory and diagnostic state on failure; never remove
    # another project's resources or retry an uncertain start automatically.
    subprocess.run(cmd + ["up", "-d", "--no-build", "--pull", "never", "--wait", "--wait-timeout", "60"], check=True)
    rows = json.loads(compose.storage.docker("ps", "--filter", label, "--format", "{{json .}}").replace("\n", ",").join(["[", "]"]))
    expected = {"san": 2, "nas": 2, "capacity": 1}[args.module]
    if len(rows) != expected:
        raise ValueError("unexpected running service count")
    receipt = {"classification": "STORAGE_LAB_ACTIVATION_ONLY", "project": project,
               "module": args.module, "source_sha": args.source, "services_running": len(rows),
               "compose_sha256": compose.storage.digest(args.destination / "compose.json"),
               "signature_verified": False, "functional_qualification": False, "production_authorized": False}
    (args.destination / "activation.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt))

if __name__ == "__main__":
    main()
