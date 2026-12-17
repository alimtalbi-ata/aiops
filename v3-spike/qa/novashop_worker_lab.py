"""Hosted runner bridge identity and real Temporal history for E34 Worker LAB."""
from pathlib import Path
import hashlib
import http.client
import ipaddress
import json
import os
import re
import subprocess
from http.server import BaseHTTPRequestHandler,HTTPServer
import threading
import secrets
from novashop_s3_admission import require
from novashop_redis_campaign import docker

NETWORK="novashop-e34-owner"
def worker_identity():
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("NOVASHOP_S3_EFFECT_LAB")=="1")
    rows=json.loads(docker("network","inspect",NETWORK))
    require(len(rows)==1);n=rows[0]
    require(n["Name"]==NETWORK and n["Driver"]=="bridge" and n["Scope"]=="local"
            and n["Labels"].get("aiops.lab")=="novashop-e34" and len(n["Containers"])==1)
    cid,entry=next(iter(n["Containers"].items()))
    row,=json.loads(docker("inspect",cid))
    require(row["Config"]["Labels"]["com.docker.compose.service"]=="worker"
            and row["Config"]["Labels"]["com.docker.compose.project"]=="aiops-v3-poc"
            and row["State"]["Health"]["Status"]=="healthy"
            and not any("docker.sock" in (m.get("Source","")+m.get("Destination","")) for m in row["Mounts"])
            and not row["HostConfig"]["Privileged"])
    config,=n["IPAM"]["Config"]
    net=ipaddress.ip_network(config["Subnet"]);gateway=ipaddress.ip_address(config["Gateway"])
    ip=ipaddress.ip_interface(entry["IPv4Address"]).ip
    require(ip.version==gateway.version==4 and ip in net and gateway in net and ip!=gateway
            and ip.is_private and gateway.is_private)
    require(row["NetworkSettings"]["Networks"][NETWORK]["IPAddress"]==str(ip))
    require("novashop-target:"+str(gateway) in row["HostConfig"]["ExtraHosts"]
            or "novashop-target="+str(gateway) in row["HostConfig"]["ExtraHosts"])
    return {"container_id":cid,"gateway":str(gateway),"worker_ip":str(ip),"network_id":n["Id"]}

def preflight_owner_bridge(identity):
    """Prove unprivileged bind, actual Worker DNS and private TCP path before fault.
    No action route, admission, or credential; close listener before live owner.
    """
    require(worker_identity()==identity)
    nonce=secrets.token_hex(16)
    received=[]
    class Probe(BaseHTTPRequestHandler):
        def setup(self):
            super().setup();self.connection.settimeout(3)
        def log_message(self,*args):pass
        def do_GET(self):
            if self.client_address[0]!=identity["worker_ip"] or self.path!="/ready/"+nonce:
                self.send_error(404);return
            received.append(self.client_address[0])
            body=nonce.encode()
            self.send_response(200);self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    with HTTPServer((identity["gateway"],18190),Probe) as server:
        server.timeout=4
        thread=threading.Thread(target=server.handle_request,daemon=True);thread.start()
        try:
            code="import http.client,sys; c=http.client.HTTPConnection('novashop-target',18190,timeout=3); c.request('GET','/ready/'+sys.argv[1]); r=c.getresponse(); print(r.status,r.read(65).decode()); c.close()"
            actual=subprocess.check_output(["docker","exec",identity["container_id"],"python","-c",code,nonce],timeout=8).decode().strip()
            require(actual=="200 "+nonce and received==[identity["worker_ip"]])
        finally:
            thread.join(timeout=5)
            require(not thread.is_alive())
    return {"classification":"NOVASHOP_PRIVATE_BRIDGE_PREFLIGHT","port":18190,
            "worker_source_ip_verified":True,"bind_verified":True,"worker_dns_and_http_verified":True,
            "production_authorized":False}

class WorkerHTTPRejected(ValueError):
    def __init__(self,status):
        self.status=status
        super().__init__("Worker HTTP rejected")

def preflight_worker_profile(identity):
    """Check exact profile and tokens inside actual Worker, never export secrets."""
    code=("import sys,hashlib,hmac,os; from worker.v3_novashop_activity import novashop_enabled; "
          "expected=sys.stdin.read().splitlines(); "
          "actual=[hashlib.sha256(os.environ.get(k,'').encode()).hexdigest() for k in ('V3_NOVASHOP_ACTIVITY_TOKEN','V3_NOVASHOP_READBACK_TOKEN','V3_NOVASHOP_OCI_S3_IMAGE','V3_NOVASHOP_OCI_BOM_SHA256')]; "
          "sys.exit(0 if novashop_enabled() and len(expected)==4 and all(hmac.compare_digest(a,b) for a,b in zip(actual,expected)) else 1)")
    fingerprints="\n".join(hashlib.sha256(os.environ.get(k,"").encode()).hexdigest() for k in
                           ("V3_NOVASHOP_ACTIVITY_TOKEN","V3_NOVASHOP_READBACK_TOKEN","V3_NOVASHOP_OCI_S3_IMAGE","V3_NOVASHOP_OCI_BOM_SHA256"))+"\n"
    subprocess.run(["docker","exec","-i",identity["container_id"],"python","-c",code],
                   input=fingerprints.encode(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=8,check=True)
    # An empty payload must be rejected before any submission, proving the route is
    # enabled and the caller authenticated without creating a workflow.
    try:
        call_worker(identity,"POST","/api/v3/lab/novashop-s3/autonomous-start/RUN-0000000000000000",{})
    except WorkerHTTPRejected as exc:
        require(exc.status==422)
    else:raise ValueError("invalid submission accepted")
    return {"classification":"NOVASHOP_WORKER_PROFILE_PREFLIGHT","profile_enabled":True,
            "credential_bindings_verified":True,"invalid_submission_http_status":422,"production_authorized":False}

def call_worker(identity,method,path,body=None):
    require(method in ("GET","POST") and (path=="/health" or re.fullmatch(r"/api/v3/lab/novashop-s3/autonomous-start/RUN-[A-F0-9]{16}",path)))
    conn=http.client.HTTPConnection(identity["worker_ip"],815,timeout=5)
    try:
        conn.request(method,path,body=None if body is None else json.dumps(body),
                     headers={"Authorization":"Bearer "+os.environ["V3_LAB_TOKEN"],"Content-Type":"application/json"})
        with conn.getresponse() as r:
            raw=r.read(65537)
            if r.status!=200:raise WorkerHTTPRejected(r.status)
            require(len(raw)<=65536)
        return json.loads(raw)
    finally:conn.close()

HISTORY_SCRIPT = Path(__file__).with_name("novashop_temporal_history.py").read_text(encoding="utf-8")
def execute_worker(identity,rid,args):
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid))
    submitted=call_worker(identity,"POST","/api/v3/lab/novashop-s3/autonomous-start/"+rid,args)
    require(submitted=={"workflow_id":rid,"run_id":rid,"executor":"temporal","classification":"V3_NOVASHOP_S3_WORKER_SUBMITTED","production_authorized":False})
    raw=subprocess.check_output(["docker","exec",identity["container_id"],"python","-c",HISTORY_SCRIPT,rid],timeout=35)
    require(len(raw)<=65536)
    return submitted,json.loads(raw)
