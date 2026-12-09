"""Read-only E32 preflight on the exact signed full cold receiver.

Invoke after the existing cold importer, before application startup. Never
starts containers, modifies volumes, or makes an incident eligible for action.
"""
import argparse
from importlib import import_module
import json
import os

from distribution_manifest import read_regular
from e32_full_cold_metadata_preflight import validate_cold_readback
from oci_transport import require


def read_json(path, limit):
    def unique_pairs(pairs):
        obj = {}
        for key, value in pairs:
            require(key not in obj, "duplicate JSON key")
            obj[key] = value
        return obj
    return json.loads(read_regular(path, limit), object_pairs_hook=unique_pairs)


def require_isolated_ci(root, docker):
    uid = os.getuid()
    env = os.environ
    require(uid != 0 and env.get("GITHUB_ACTIONS") == "true"
            and env.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and env.get("V3_ROOT") == str(root)
            and env.get("DOCKER_HOST") == f"unix:///run/user/{uid}/docker.sock",
            "isolated CI only")
    st = root.stat()
    require(root.resolve() == root and st.st_uid == uid and st.st_mode & 0o777 == 0o700,
            "private receiver root")
    options = json.loads(docker("info", "--format", "{{json .SecurityOptions}}"))
    require(type(options) is list and any(type(x) is str and
            "name=rootless" in x.split(",") for x in options)
            and docker("info", "--format", "{{.DockerRootDir}}") == str(root / "docker-data"),
            "wrong daemon")


def readback(args, cold):
    root, docker = cold.ROOT, cold.docker
    require_isolated_ci(root, docker)
    daemon_before = docker("info", "--format", "{{.ID}}")
    _, _, bom, _ = cold.admit(root, args)
    out = root / "full-receiver-proof"
    require(out.resolve() == out and out.is_dir(), "private receipt directory")
    receipt = read_json(out / "receipt.json", 8192)
    sealed = read_json(out / "cold-images.json", 128 * 1024)
    local = {}
    seen_containers = docker("container", "ls", "-aq").splitlines()
    seen_volumes = docker("volume", "ls", "-q").splitlines()
    require(not seen_containers and not seen_volumes, "not a fresh application environment")
    for role, expected in sorted(bom["images"].items()):
        # Only the reference from the independently admitted signed BOM is queried.
        row, = json.loads(docker("image", "inspect", expected["reference"]))
        local[role] = row
    seen_containers += docker("container", "ls", "-aq").splitlines()
    seen_volumes += docker("volume", "ls", "-q").splitlines()
    daemon_after = docker("info", "--format", "{{.ID}}")
    return validate_cold_readback(
        receipt=receipt, admitted_bom=bom, sealed=sealed, live_images=local,
        source=cold.SOURCE, producer_run=cold.PRODUCER_RUN, producer_daemon=args.producer_daemon,
        bom_digest=args.bom_sha, archive_digest=args.archive_sha,
        daemon_before=daemon_before, daemon_after=daemon_after,
        containers=seen_containers, volumes=seen_volumes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("key_sha", "producer_daemon", "bom_sha", "archive_sha"):
        parser.add_argument(name)
    cold = import_module("full-enterprise-cold-oci")
    print(json.dumps(readback(parser.parse_args(), cold), sort_keys=True))
