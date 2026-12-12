"""One disposable signed Storage transport check, not an incident or model recipe."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
from common_oci_cold_receiver import COLD, IDENTITY, base_identity
from named_e17_signed_render import project_base
from runtime_payload import read_regular, sha, require
from storage_signed_internal_plan import PROJECT, overlay, validate, validate_container, validate_members, COMPOSE_SHA
from storage_signed_internal_client import SOURCE

ROLES={"postgres","core","evidence","twin"}

def docker(*args,timeout=60):
    return subprocess.check_output(["docker",*args],text=True,stderr=subprocess.PIPE,timeout=timeout).strip()

def run(pins,digest,trace):
    trace.phase="EXACT_RECEIVER"
    source,expected=base_identity(pins,digest)
    root=COLD.ROOT
    require(os.getenv("V3_ROOT")==str(root) and os.getuid()!=0,"private LAB only")
    trace.phase="ROOTLESS_IDENTITY"
    daemon=docker("info","--format","{{.ID}}")
    require("name=rootless" in docker("info","--format","{{json .SecurityOptions}}")
            and docker("info","--format","{{.DockerRootDir}}")==str(root/"docker-data"),"rootless identity")
    trace.phase="COLD_RECEIPT"
    receipt=json.loads(read_regular(root/"full-receiver-proof/receipt.json"))
    require(receipt["source_sha"]==source and receipt["producer_run"]==IDENTITY[1]
            and receipt["receiver_daemon"]==daemon!=expected.producer_daemon
            and receipt["bom_sha256"]==expected.bom_sha and receipt["archive_sha256"]==expected.archive_sha
            and receipt["result"]=="PASS" and receipt["images"]==receipt["restored_manifests"]==24
            and receipt["application_containers_started"]==0 and receipt["production_authorized"] is False
            and all(receipt[k] is True for k in ("signature_verified","support_verified","sbom_verified")),"foreign cold receipt")
    trace.phase="FRESH_DAEMON"
    require(not any(docker(k,"ls",flag) for k,flag in (("container","-aq"),("volume","-q"))),"receiver not fresh")
    trace.phase="SIGNED_SUPPORT"
    signed,_,bom,_=COLD.admit(root,expected,source=source,named_e17=True)
    inbox=root/"receiver-inbox/bundle"
    manifest=read_regular(inbox/"console-distribution-manifest.json")
    require(sha(manifest)==signed["statement"]["support_manifest_sha256"],"support changed")
    state=root/("base-"+PROJECT)
    state.mkdir(mode=0o700,exist_ok=False)
    bundle=state/"bundle"
    trace.phase="BASE_PROJECTION"
    project_base(inbox,bundle,source,bom,json.loads(manifest)["files"])
    require(hashlib.sha256(read_regular(bundle/"compose.yml")).hexdigest()==COMPOSE_SHA,"foreign compose")
    token=secrets.token_hex(32)
    env=state/"lab.env"
    with env.open("x") as f:f.write("V3_DB_PASSWORD="+secrets.token_hex(24)+"\nV3_LAB_TOKEN="+token+"\n")
    extra=state/"storage-internal.json"
    with extra.open("x") as f:json.dump(overlay(),f,sort_keys=True)
    cmd=("compose","--project-name",PROJECT,"--project-directory",str(bundle),"--env-file",str(env),"-f",str(bundle/"compose.yml"))
    merged=cmd+("-f",str(extra))
    trace.phase="COMPOSE_OVERLAY"
    config=json.loads(docker(*cmd,"config","--format","json"))
    check=validate(config,json.loads(docker(*merged,"config","--format","json")))
    trace.phase="IMAGE_IDENTITIES"
    for role in ROLES|{"enterprise-owner"}:
        entry=bom["images"][role]
        image,=json.loads(docker("image","inspect",entry["reference"]))
        require(image["Id"]==entry["engine_image_id"] and entry["reference"] in image["RepoDigests"],"foreign image")
    # Start only required services on the new project; no worker, policy or model.
    trace.phase="SERVICE_START"
    docker(*merged,"up","-d","--no-build","--pull","never","--wait","--wait-timeout","180",*sorted(ROLES),timeout=240)
    trace.phase="BACKEND_ISOLATION"
    net=PROJECT+"_backend"
    require(docker("network","inspect","--format","{{.Internal}}",net)=="true","backend not internal")
    containers={}
    for cid in docker("container","ls","-aq","--no-trunc","--filter","label=com.docker.compose.project="+PROJECT).splitlines():
        trace.phase="CONTAINER_IDENTITIES"
        row,=json.loads(docker("inspect","--type","container",cid))
        role=row["Config"]["Labels"]["com.docker.compose.service"]
        require(role in ROLES and role not in containers,"foreign service")
        trace.phase="PORT_BINDINGS"
        validate_container(row,role,bom["images"][role]["engine_image_id"],net)
        require(row["Id"]==cid,"foreign container ID")
        containers[role]=row["Id"]
    trace.phase="RUNTIME_INVENTORY"
    require(set(containers)==ROLES and docker("info","--format","{{.ID}}")==daemon,"incomplete runtime")
    trace.phase="BACKEND_MEMBERSHIP"
    def members():
        row,=json.loads(docker("network","inspect",net))
        require(row["Internal"] is True and row["Labels"]["com.docker.compose.project"]==PROJECT,"foreign network")
        return set(row["Containers"] or {})
    validate_members(containers,members())
    trace.phase="INTERNAL_CLIENT"
    name=PROJECT+"-probe"
    require(not docker("container","ls","-aq","--filter","name=^/"+name+"$"),"existing client")
    client=read_regular(Path(__file__).with_name("storage_signed_internal_client.py"),65536)
    require(hashlib.sha1(b"blob "+str(len(client)).encode()+b"\x00"+client).hexdigest()=="4068c0514fd4e4fd6799c82b9a85822dfae5e341","foreign client")
    probe=subprocess.run(["docker","run","--rm","-i","--name",name,"--network",net,"--pull","never",
        "--user","1000:1000","--read-only","--cap-drop","ALL","--security-opt","no-new-privileges",
        "--entrypoint","python",bom["images"]["enterprise-owner"]["reference"],"-I","-B","-c",client.decode("utf-8")],
        input=token,text=True,capture_output=True,timeout=40,check=True)
    require(0<len(probe.stdout)<=8192,"bounded client receipt")
    report=json.loads(probe.stdout)
    require(report=={"classification":"V3_STORAGE_INTERNAL_CLIENT_READBACK_ONLY","result":"PASS",
        "source_sha":SOURCE,"health":{"core":200,"evidence":200,"twin":200},
        "missing_run_auth_status":401,"missing_run_authenticated_status":503,"requests":5,
        "incident_created":False,"model_inference_performed":False,"action_authorized":False,
        "production_authorized":False},"unverified client receipt")
    trace.phase="CLIENT_REMOVAL"
    require(not docker("container","ls","-aq","--filter","name=^/"+name+"$")
            and docker("info","--format","{{.ID}}")==daemon,"client or daemon changed")
    validate_members(containers,members())
    trace.phase="DATABASE_READBACK"
    counts={}
    for table in ("runs","incidents","evidence","gates","execution_receipts"):
        raw=docker(*merged,"exec","-T","postgres","psql","-X","-A","-t","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops","-c","BEGIN READ ONLY; SELECT count(*) FROM aiops."+table+"; COMMIT;")
        lines=raw.splitlines()
        require(lines==["BEGIN","0","COMMIT"],"nonempty disposable database")
        counts[table]=0
    trace.phase="RECEIPT_WRITE"
    check.update(classification="V3_STORAGE_SIGNED_INTERNAL_TRANSPORT_ONLY",receiver_daemon=daemon,
                 producer_run=IDENTITY[1],runtime_exercised=True,containers=containers,health=report["health"],client_image=bom["images"]["enterprise-owner"]["reference"],client_removed=True,
                 missing_run_auth_status=401,missing_run_authenticated_status=503,counts=counts,
                 coordinator_executed=False,model_inference_performed=False,action_authorized=False)
    with (root/"storage-internal-runtime-receipt.json").open("x") as f:json.dump(check,f,sort_keys=True)
    from storage_signed_incident_join import execute
    execute(root,state,merged,net,daemon,containers,bom,token,docker,members,trace)
    # No destructive teardown; hosted runner disposes this unique project.

class Trace:
    phase="ARGUMENTS"

    def failure(self,e):
        # Only fixed codes, never a response, command, credential or exception text.
        phase=self.phase if self.phase in ("ARGUMENTS", "EXACT_RECEIVER", "ROOTLESS_IDENTITY", "COLD_RECEIPT", "FRESH_DAEMON", "SIGNED_SUPPORT", "BASE_PROJECTION", "COMPOSE_OVERLAY", "IMAGE_IDENTITIES", "SERVICE_START", "BACKEND_ISOLATION", "CONTAINER_IDENTITIES", "PORT_BINDINGS", "RUNTIME_INVENTORY", "BACKEND_MEMBERSHIP", "INTERNAL_CLIENT", "CLIENT_REMOVAL", "DATABASE_READBACK", "RECEIPT_WRITE", "STORAGE_SUPPORT", "STORAGE_TWIN_SEED", "STORAGE_PUBLICATION", "STORAGE_CONTEXT", "STORAGE_PG_READBACK", "STORAGE_JOIN_RECEIPT", "STORAGE_MODELS_READY", "STORAGE_PERSISTED_REVIEW") else "UNKNOWN"
        kind=("TIMEOUT" if isinstance(e,subprocess.TimeoutExpired) else
              "COMMAND" if isinstance(e,subprocess.SubprocessError) else
              "OS" if isinstance(e,OSError) else "CONTRACT")
        return "V3_STORAGE_INTERNAL_RUNTIME_REJECTED:"+phase+":"+kind

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pins",type=Path);p.add_argument("digest")
    p.add_argument("--authorized-lab",action="store_true",required=True)
    a=p.parse_args()
    os.umask(0o077)
    trace=Trace()
    try:run(a.pins,a.digest,trace)
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as e:
        raise SystemExit(trace.failure(e)) from None
