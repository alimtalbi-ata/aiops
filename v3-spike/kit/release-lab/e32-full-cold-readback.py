"""Read-only E32 preflight on the exact signed full cold receiver.

Invoke after the existing cold importer, before application startup. Never
starts containers, modifies volumes, or makes an incident eligible for action.
"""
import argparse
from importlib import import_module
import json
import os

import yaml

from distribution_manifest import read_regular, sha
from e32_cache_receiver_overlay import render_overlay
from e32_full_owner_imports import check_owner
from e32_full_cold_metadata_preflight import validate_cold_readback
from oci_transport import parse, require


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


def admitted_readback(args, cold):
    root, docker = cold.ROOT, cold.docker
    require_isolated_ci(root, docker)
    daemon_before = docker("info", "--format", "{{.ID}}")
    signed, _, bom, _ = cold.admit(root, args)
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
    witness = validate_cold_readback(
        receipt=receipt, admitted_bom=bom, sealed=sealed, live_images=local,
        source=cold.SOURCE, producer_run=cold.PRODUCER_RUN, producer_daemon=args.producer_daemon,
        bom_digest=args.bom_sha, archive_digest=args.archive_sha,
        daemon_before=daemon_before, daemon_after=daemon_after,
        containers=seen_containers, volumes=seen_volumes)

    return witness, signed, bom


def readback(args, cold):
    return admitted_readback(args, cold)[0]


def full_overlay(args, cold, *, probe_owner=False):
    """Produce a local plan from the live preflight, not from a standalone receipt."""
    witness, signed, bom = admitted_readback(args, cold)
    bundle = cold.ROOT / "receiver-inbox" / "bundle"
    support = read_regular(bundle / "console-distribution-manifest.json", 16 * 1024**2)
    require(sha(support) == signed["statement"]["support_manifest_sha256"],
            "support manifest changed after admission")
    compose = read_regular(bundle / "compose.yml", 16 * 1024**2)
    require(sha(compose) == "sha256:" + parse(support)["files"]["compose.yml"],
            "signed Compose changed after admission")
    result = render_overlay(yaml.safe_load(compose), bom,
                            source_sha=witness["source_sha"], producer_run=witness["producer_run"])
    result |= {
        "classification": "E32_FULL_SIGNED_RECEIVER_LOCAL_OVERLAY_ONLY",
        "cold_preflight": witness,
        "signed_compose_sha256": sha(compose),
        "signed_support_sha256": sha(support),
        "bom_sha256": args.bom_sha,
        "archive_sha256": args.archive_sha,
        "action_authorized": False,
    }

    if probe_owner:
        result["owner_import_only"] = check_owner(cold.docker, result, bom)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("key_sha", "producer_daemon", "bom_sha", "archive_sha"):
        parser.add_argument(name)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-owner-and-plan", action="store_true", help="Probe imports in the admitted Owner and emit the plan")
    mode.add_argument("--plan-overlay", action="store_true", help="Render only the verified local LAB overlay")
    args = parser.parse_args()
    cold = import_module("full-enterprise-cold-oci")
    if args.plan_overlay or args.check_owner_and_plan:
        result = full_overlay(args, cold, probe_owner=args.check_owner_and_plan)
    else:
        result = readback(args, cold)
    print(json.dumps(result, sort_keys=True))
