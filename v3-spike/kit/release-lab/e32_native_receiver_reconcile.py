"""Trusted signed receiver host adapter; no Docker socket in any LAB service.

Called only after the existing cold signature/manifest/claim checks and the
owner job exit. The caller must pass the private directory of this invocation.
A changed runtime after the write invalidates the proof, not the transaction.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from e32_cache_receiver_overlay import ROLES
from e32_receiver_runtime_identity import runtime_identity, require_same_runtime

PROJECT = "v3-e32-signed-action"
NETWORK = PROJECT + "_backend"
VOLUME = PROJECT + "-owner-state"


def require(ok):
    if not ok:
        raise ValueError("unverified native receiver job")


def read(path, limit=524288):
    with path.open("rb") as stream:
        raw = stream.read(limit+1)
    require(0 < len(raw) <= limit)
    def unique(rows):
        out = {}
        for k,v in rows:
            require(k not in out)
            out[k] = v
        return out
    return json.loads(raw, object_pairs_hook=unique)


def docker(*args):
    return subprocess.check_output(["docker", *args], timeout=30, stderr=subprocess.PIPE).decode()


def inspect_one(identifier):
    row, = json.loads(docker("inspect", identifier))
    return row


def observe(cold, sealed, source, producer):
    rows = {}
    for role in ROLES:
        ids = docker("ps", "--no-trunc", "-q",
            "--filter", "label=com.docker.compose.project="+PROJECT,
            "--filter", "label=com.docker.compose.service="+role).splitlines()
        require(len(ids)==1)
        row = inspect_one(ids[0])
        require(set(row["NetworkSettings"]["Networks"]) == {NETWORK}
                and not row["HostConfig"]["Privileged"]
                and not row["HostConfig"]["PortBindings"])
        rows[role] = row
    require(docker("network","inspect","--format","{{.Internal}}",NETWORK).strip()=="true")
    return runtime_identity(cold=cold,sealed_images=sealed,live=rows,
        daemon_id=docker("info","--format","{{.ID}}").strip(),
        source_sha=source,producer_run=producer)


def run(root, private):
    source=os.environ["E32_SIGNED_EXPECTED_SOURCE_SHA"]
    producer=int(os.environ["E32_SIGNED_EXPECTED_PRODUCER_RUN"])
    require(os.environ.get("GITHUB_ACTIONS")=="true"
            and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("GITHUB_RUN_ATTEMPT")=="1"
            and root==Path("/tmp/aiops-v3-rootless-ci")
            and os.environ.get("V3_ROOT")==str(root)
            and os.getuid()!=0
            and os.environ.get("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock"
            and docker("info","--format","{{.DockerRootDir}}").strip()==str(root/"docker-data")
            and "name=rootless" in docker("info","--format","{{json .SecurityOptions}}")
            and private.parent==root and private.resolve()==private
            and private.name.startswith("e32-action-private.")
            and private.stat().st_uid==os.getuid() and private.stat().st_mode & 0o777==0o700)
    cold=read(root/"receiver-proof/receipt.json")
    sealed=read(root/"receiver-proof/cold-images.json")
    claim=read(root/"e32-action-claimed/tuple.json")
    require(claim["source_sha"]==source and claim["producer_run"]==producer
            and claim["receiver_daemon"]==cold["receiver_daemon"]
            and claim["production_authorized"] is False)
    bom=read(root/"receiver-inbox/bundle/enterprise-console-bom.json")
    ref=bom["images"]["enterprise-owner"]["reference"]
    require(re.fullmatch(r"[^\s]+@sha256:[a-f0-9]{64}",ref) is not None
            and bom["source_sha"]==source and bom["production_authorized"] is False)
    before=observe(cold,sealed,source,producer)
    owner_container=inspect_one("dependency-target")
    require(owner_container["Image"]==sealed["enterprise-owner"]["engine_image_id"]
            and owner_container["State"]["Running"] is False
            and owner_container["State"]["ExitCode"]==0
            and any(m["Type"]=="volume" and m["Name"]==VOLUME
                    and m["Destination"]=="/state" for m in owner_container["Mounts"]))
    ready,owner,driver=(read(private/name) for name in ("ready.json","owner.json","driver.json"))
    rid,incident=ready["run_id"],ready["incident_id"]
    pin=driver["temporal_history"]["temporal_run_id"]
    require(ready["source_sha"]==owner["source_sha"]==driver["source_sha"]==source
            and owner["owner_handoff"]==ready and driver["run_id"]==rid
            and driver["incident_id"]==incident
            and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",pin) is not None)
    # This subprocess, unlike the action Owner, has the existing private Core DB
    # authority. No socket, action token, source mount or privileged mode.
    token=os.environ["V3_LAB_TOKEN"]
    password=os.environ["V3_DB_PASSWORD"]
    env=dict(os.environ, AIOPS_V3_E32_NATIVE_RECONCILE_JOB="1",
        V3_CLIENT_SOURCE_SHA=source,V3_E32_INSTALLATION_ID=before.daemon_id,
        V3_E32_RUN_ID=rid,V3_E32_INCIDENT_ID=incident,V3_E32_TEMPORAL_RUN_ID=pin,
        AIOPS_INTERNAL_TOKEN=token,DATABASE_URL=f"postgresql://aiops:{password}@postgres:5432/aiops")
    keys=("AIOPS_V3_E32_NATIVE_RECONCILE_JOB","V3_CLIENT_SOURCE_SHA",
        "V3_E32_INSTALLATION_ID","V3_E32_RUN_ID","V3_E32_INCIDENT_ID",
        "V3_E32_TEMPORAL_RUN_ID","AIOPS_INTERNAL_TOKEN","V3_LAB_TOKEN","DATABASE_URL")
    require_same_runtime(before,observe(cold,sealed,source,producer))
    cmd=["docker","run","--rm","-i","--network",NETWORK,"--pull","never",
        "--user","1000:1000","--read-only","--cap-drop","ALL",
        "--security-opt","no-new-privileges","--mount",
        f"type=volume,source={VOLUME},target=/state,readonly"]
    for key in keys:
        cmd.extend(["-e",key])
    cmd.extend(["--entrypoint","python",ref,"-B","/lab/qa/dependency_cache_native_job.py"])
    # The receipt is deliberately not exported unless both native observations agree.
    output=subprocess.run(cmd,input=json.dumps([owner,driver]).encode(),env=env,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=60).stdout
    require(0<len(output)<=65536)
    result=json.loads(output)
    require(result["run_id"]==rid and result["incident_id"]==incident
            and result["temporal_run_id"]==pin and result["source_sha"]==source
            and result["status"] in ("RESOLVED","BLOCKED")
            and result["production_authorized"] is False and result["learn_eligible"] is False)
    require_same_runtime(before,observe(cold,sealed,source,producer))
    return result


if __name__=="__main__":
    try:
        require(len(sys.argv)==3)
        result=run(Path(sys.argv[1]),Path(sys.argv[2]))
    except Exception:
        raise SystemExit("E32_NATIVE_RECEIVER_RECONCILIATION_REJECTED") from None
    print(json.dumps(result,sort_keys=True))
