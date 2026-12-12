"""One disposable signed Storage transport check, not an incident or model recipe."""
import argparse
import hashlib
from http.client import HTTPConnection
from importlib import import_module
import json
import os
from pathlib import Path
import secrets
import subprocess
from common_oci_cold_receiver import COLD, IDENTITY, base_identity
from named_e17_signed_render import project_base
from runtime_payload import read_regular, sha, require
from storage_signed_loopback_plan import PROJECT, PORTS, overlay, validate, COMPOSE_SHA

ROLES={"postgres","core","evidence","twin"}

def docker(*args,timeout=60):
    return subprocess.check_output(["docker",*args],text=True,stderr=subprocess.PIPE,timeout=timeout).strip()

def request(port,path,token=None):
    c=HTTPConnection("127.0.0.1",port,timeout=5)
    try:
        c.request("GET",path,headers={} if token is None else {"Authorization":"Bearer "+token})
        r=c.getresponse()
        data=r.read(65537)
        require(0<len(data)<=65536,"bounded response")
        return r.status,json.loads(data)
    finally:
        c.close()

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
    extra=state/"storage-loopback.json"
    with extra.open("x") as f:json.dump(overlay(),f,sort_keys=True)
    cmd=("compose","--project-name",PROJECT,"--project-directory",str(bundle),"--env-file",str(env),"-f",str(bundle/"compose.yml"))
    merged=cmd+("-f",str(extra))
    trace.phase="COMPOSE_OVERLAY"
    config=json.loads(docker(*cmd,"config","--format","json"))
    check=validate(config,json.loads(docker(*merged,"config","--format","json")))
    trace.phase="IMAGE_IDENTITIES"
    for role in ROLES:
        entry=bom["images"][role]
        image,=json.loads(docker("image","inspect",entry["reference"]))
        require(image["Id"]==entry["engine_image_id"] and entry["reference"] in image["RepoDigests"],"foreign image")
    # Start only required services on the new project; no worker, policy or model.
    trace.phase="SERVICE_START"
    docker(*merged,"up","-d","--no-build","--pull","never","--wait","--wait-timeout","180",*sorted(ROLES),timeout=240)
    trace.phase="BACKEND_ISOLATION"
    net=PROJECT+"_backend"
    require(docker("network","inspect","--format","{{.Internal}}",net)=="true","backend not internal")
    trace.phase="CONTAINER_IDENTITIES"
    containers={}
    for cid in docker("container","ls","-aq","--filter","label=com.docker.compose.project="+PROJECT).splitlines():
        row,=json.loads(docker("inspect","--type","container",cid))
        role=row["Config"]["Labels"]["com.docker.compose.service"]
        require(role in ROLES and role not in containers and row["Image"]==bom["images"][role]["engine_image_id"]
                and row["State"]["Running"] is True and not row["HostConfig"]["Privileged"]
                and set(row["NetworkSettings"]["Networks"])=={net},"foreign container")
        trace.phase="PORT_BINDINGS"
        bindings=row["HostConfig"]["PortBindings"] or {}
        actual=row["NetworkSettings"]["Ports"] or {}
        if role in PORTS:
            h,t=PORTS[role]
            require(bindings=={str(t)+"/tcp":[{"HostIp":"127.0.0.1","HostPort":str(h)}]},"foreign binding")
            require(actual.get(str(t)+"/tcp")==bindings[str(t)+"/tcp"],"port not published as expected")
        else:require(not bindings and not any(actual.values()),"unexpected postgres port")
        containers[role]=cid
    trace.phase="RUNTIME_INVENTORY"
    require(set(containers)==ROLES and docker("info","--format","{{.ID}}")==daemon,"incomplete runtime")
    trace.phase="LOOPBACK_HEALTH"
    health={}
    for role,(port,_) in PORTS.items():
        status,body=request(port,"/health")
        require(status==200 and body["status"]=="ok" and body["component"]==role,"service unavailable")
        health[role]=status
    # Reserved absent Run: check opt-in and bearer fence without creating any data.
    route="/api/noc/runs/RUN-0000000000000000/storage-selection"
    trace.phase="AUTH_FENCE"
    status,body=request(PORTS["core"][0],route)
    require(status==401 and body.get("detail")=="invalid_noc_core_token","auth fence missing")
    trace.phase="ABSENT_RUN"
    status,body=request(PORTS["core"][0],route,token)
    require(status==503 and body.get("detail")=="storage_selection_unavailable","absent run not refused")
    trace.phase="DATABASE_READBACK"
    counts={}
    for table in ("runs","incidents","evidence","gates","execution_receipts"):
        raw=docker(*merged,"exec","-T","postgres","psql","-X","-A","-t","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops","-c","BEGIN READ ONLY; SELECT count(*) FROM aiops."+table+"; COMMIT;")
        lines=raw.splitlines()
        require(lines==["BEGIN","0","COMMIT"],"nonempty disposable database")
        counts[table]=0
    trace.phase="RECEIPT_WRITE"
    check.update(classification="V3_STORAGE_SIGNED_LOOPBACK_TRANSPORT_ONLY",receiver_daemon=daemon,
                 producer_run=IDENTITY[1],runtime_exercised=True,containers=containers,health=health,
                 missing_run_auth_status=401,missing_run_authenticated_status=503,counts=counts,
                 coordinator_executed=False,model_inference_performed=False,action_authorized=False)
    with (root/"storage-loopback-runtime-receipt.json").open("x") as f:json.dump(check,f,sort_keys=True)
    # No destructive teardown; hosted runner disposes this unique project.

class Trace:
    phase="ARGUMENTS"

    def failure(self,e):
        # Only fixed codes, never a response, command, credential or exception text.
        phase=self.phase if self.phase in ("ARGUMENTS", "EXACT_RECEIVER", "ROOTLESS_IDENTITY", "COLD_RECEIPT", "FRESH_DAEMON", "SIGNED_SUPPORT", "BASE_PROJECTION", "COMPOSE_OVERLAY", "IMAGE_IDENTITIES", "SERVICE_START", "BACKEND_ISOLATION", "CONTAINER_IDENTITIES", "PORT_BINDINGS", "RUNTIME_INVENTORY", "LOOPBACK_HEALTH", "AUTH_FENCE", "ABSENT_RUN", "DATABASE_READBACK", "RECEIPT_WRITE") else "UNKNOWN"
        kind=("TIMEOUT" if isinstance(e,subprocess.TimeoutExpired) else
              "COMMAND" if isinstance(e,subprocess.SubprocessError) else
              "OS" if isinstance(e,OSError) else "CONTRACT")
        return "V3_STORAGE_LOOPBACK_RUNTIME_REJECTED:"+phase+":"+kind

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
