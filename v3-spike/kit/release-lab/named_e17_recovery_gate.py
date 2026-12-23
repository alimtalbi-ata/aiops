"""Fail-closed admission for the dedicated named recovery LAB."""
import os
from pathlib import Path

BRANCH = "lab/e17-named-recovery-20261223"
SOURCE = "628ff586c1acfba02b197a5f92c9bfa1ce9cb930"
PRODUCER = 51316178003
PROJECT = "v3-e17-named-installed-ci"
ROOT = Path("/tmp/aiops-v3-rootless-ci")

def admit(root, project, bom, cold):
    if not (
        os.getenv("GITHUB_ACTIONS") == "true"
        and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
        and os.getenv("GITHUB_REF_NAME") == BRANCH
        and os.getenv("E17_NAMED_RECOVERY") == "1"
        and os.getuid() != 0
        and root == ROOT and root.resolve() == root
        and root.stat().st_uid == os.getuid()
        and not root.stat().st_mode & 0o077
        and project == PROJECT
        and bom["source_sha"] == cold["source_sha"] == SOURCE
        and cold["producer_run"] == PRODUCER
        and cold["classification"] == "V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY"
        and cold["result"] == "PASS"
        and cold["images"] == cold["restored_manifests"] == 24
        and cold["signature_verified"] is cold["support_verified"] is cold["sbom_verified"] is True
        and cold["receiver_daemon"] != cold["producer_daemon"]
        and bom["production_authorized"] is cold["production_authorized"] is False
    ):
        raise ValueError("named recovery admission denied")


def admit_daemon(docker, cold):
    import json
    info = json.loads(docker("info", "--format", "{{json .}}"))
    if not (
        info["ID"] == cold["receiver_daemon"]
        and info["DockerRootDir"] == str(ROOT / "docker-data")
        and any("name=rootless" in option.split(",") for option in info["SecurityOptions"])
        and os.getenv("DOCKER_HOST") == f"unix:///run/user/{os.getuid()}/docker.sock"
    ):
        raise ValueError("named recovery daemon admission denied")
