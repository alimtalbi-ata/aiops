"""Disposable E36 catalog trial with an automatically provisioned LAB identity."""
import os
import re
import subprocess
import time
from pathlib import Path
from e36_backend import TARGET, REFERENCE, BACKEND, docker, healthy, networks, probe
from e36_lab_identity import resolve, IdentityUnavailable


def create(image, token):
    root = Path(__file__).resolve().parent
    args = ["docker", "--context", "rootless", "create", "--pull=never",
            "--name", "aiops-e36-catalog-trial", "--read-only", "--user", "1000:1000",
            "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--tmpfs", "/audit:rw,noexec,nosuid,nodev,size=64m,uid=1000,gid=1000,mode=0700",
            "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
            "--network", "v3-lab-enterprise_edge",
            "--mount", f"type=bind,src={root},dst=/lab/vertical,readonly",
            "--mount", f"type=bind,src={root.parent}/kit/gamma-container.py,dst=/lab/gamma-container.py,readonly",
            "-e", "AIOPS_INTERNAL_TOKEN", "-e", "AIOPS_V3_GAMMA_CONTAINER_LAB=1",
            "-e", "AIOPS_V3_GAMMA_DGX_LAB=1", "-e", "AIOPS_V3_GAMMA_DGX_FALLBACK_LAB=1",
            "-e", "AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE=qwen35-9b-shared",
            "--entrypoint", "python", image, "-B", "/lab/gamma-container.py"]
    return subprocess.check_output(args, text=True, timeout=30,
                                   env=dict(os.environ, AIOPS_INTERNAL_TOKEN=token)).strip()


def trial(token):
    if not re.fullmatch("[0-9a-f]{64}", token):
        raise SystemExit("E36_LAB_IDENTITY_UNAVAILABLE")
    image = docker("inspect", "--format", "{{.Image}}", TARGET)
    if not image.startswith("sha256:467ab2a2c1c6"):
        raise SystemExit("Unexpected E36 image")
    backend = networks(REFERENCE)[BACKEND]["NetworkID"]
    llm = networks(TARGET)["aiops-e36-llm"]["NetworkID"]
    if not healthy(probe(REFERENCE)):
        raise SystemExit("Enterprise reference unhealthy")
    cid = create(image, token)
    try:
        for network in (llm, backend):
            docker("network", "connect", network, cid)
        docker("start", cid)
        for delay in (2, 4, 6):
            time.sleep(delay)
            if docker("inspect", "--format", "{{.State.Running}}", cid) != "true":
                raise SystemExit("Candidate stopped before readiness")
            result = probe(cid, True)
            if result.get("relay") in (401, 403):
                raise SystemExit("Authorization denied; no retry")
            if healthy(result) and all(result.get(k) is True for k in ("dgx","qwen","runtime")):
                break
        else:
            raise SystemExit("Candidate health checks incomplete")
    finally:
        docker("rm", "-f", "-v", cid)
        print("E36_TRIAL_REMOVED")
    if not healthy(probe(REFERENCE)):
        raise SystemExit("Enterprise reference changed")
    print("E36_CATALOG_TRIAL_PASS")


def main():
    try:
        token = resolve()
    except IdentityUnavailable:
        raise SystemExit("E36_LAB_IDENTITY_UNAVAILABLE") from None
    trial(token)


if __name__ == "__main__":
    main()
