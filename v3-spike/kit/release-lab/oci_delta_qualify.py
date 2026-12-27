"""Targeted LAB qualification of an authenticated OCI delta."""

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

from distribution_manifest import (
    read_regular, require, sha, canonical, write_new,
)
from oci_transport import parse
from oci_delta_admission import admit


def qualify(config_path, output):
    require(os.getuid() != 0, "rootless execution required")

    config = parse(read_regular(config_path, 64 * 1024))
    receipt = admit(**config)

    require(
        receipt["result"] == "AUTHENTICATED_DELTA_CONTENT_ONLY",
        "authenticated delta required",
    )
    require(
        receipt["replaced_roles"] == ["enterprise-browser"],
        "unsupported qualification scope",
    )

    partial_raw = read_regular(config["partial_bom"], 1024**2)
    require(
        sha(partial_raw) == receipt["partial_bom_sha256"],
        "partial BOM changed",
    )

    partial = parse(partial_raw)
    image = partial["images"]["enterprise-browser"]
    digest = image["manifest_digest"]

    ref = (
        "127.0.0.1:15083/aiops-v3/"
        "enterprise-browser@" + digest
    )

    docker = ["docker", "--context", "rootless"]

    info = subprocess.check_output(
        docker + ["info", "--format", "{{json .SecurityOptions}}"],
        timeout=30,
    )
    require(
        "name=rootless" in json.loads(info),
        "rootless Docker required",
    )

    subprocess.run(
        docker + ["pull", "--platform", "linux/amd64", ref],
        check=True,
        timeout=300,
    )

    inspected = json.loads(subprocess.check_output(
        docker + ["image", "inspect", ref],
        timeout=30,
    ))[0]

    require(ref in inspected["RepoDigests"], "digest mismatch")
    require(
        inspected["Id"] == image["engine_image_id"],
        "engine identity mismatch",
    )
    require(
        inspected["Os"] == "linux"
        and inspected["Architecture"] == "amd64",
        "platform mismatch",
    )

    command = docker + [
        "run", "--rm", "--pull", "never",
        "--network", "none",
        "--read-only",
        "--tmpfs", "/tmp:rw,nosuid,nodev,size=512m",
        "--shm-size", "256m",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "-e", "HOME=/tmp",
        "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-e", "PYTHONPATH=/app:/lab:/lab/vertical:/lab/qa",
        "--entrypoint", "python",
        ref,
        "-B", "-m", "unittest", "discover",
        "-s", "/lab/qa",
        "-p", "test_enterprise_proxy_gamma_browser.py",
        "-v",
    ]

    started = time.monotonic()

    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=180,
    )

    output = Path(output)
    log = output.with_suffix(".log")

    write_new(log, result.stdout)
    print(result.stdout.decode(errors="replace"))

    require(result.returncode == 0, "qualification failed")
    require(b"Ran 1 test" in result.stdout, "test missing")

    proof = {
        **receipt,
        "result": "TARGETED_BROWSER_FIXTURE_QUALIFICATION_PASS",
        "component": "enterprise-browser",
        "candidate_digest": digest,
        "engine_image_id": inspected["Id"],
        "registry_reference": ref,
        "test_suite": "test_enterprise_proxy_gamma_browser.py",
        "test_log_sha256": sha(result.stdout),
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "component_fixture_qualification_verified": True,
        "historical_product_replay_verified": False,
        "qualification_inherited": False,
        "qualification_verified": False,
        "installation_authorized": False,
        "activated": False,
        "production_authorized": False,
        "services_restarted": 0,
    }

    write_new(output, canonical(proof))
    return proof


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("configuration")
    parser.add_argument("output")
    args = parser.parse_args()

    print(json.dumps(
        qualify(args.configuration, args.output),
        indent=2,
    ))


if __name__ == "__main__":
    main()
