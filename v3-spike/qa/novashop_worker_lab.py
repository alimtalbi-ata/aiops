"""Hosted runner bridge identity and real Temporal history for E34 Worker LAB."""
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

HISTORY_SCRIPT="""import asyncio,hashlib,json,sys
from temporalio.client import Client
async def main():
 c=await asyncio.wait_for(Client.connect('temporal:7233'),timeout=5)
 h=c.get_workflow_handle(sys.argv[1])
 result=await asyncio.wait_for(h.result(),timeout=26)
 history=await asyncio.wait_for(h.fetch_history(),timeout=5)
 events=history.events
 names=['workflow_execution_started','activity_task_scheduled','activity_task_started','activity_task_completed','workflow_execution_completed']
 selected={}
 for name in names:
  found=[e for e in events if e.HasField(name+'_event_attributes')]
  if len(found)!=1:raise ValueError('unexpected history')
  selected[name]=found[0]
 start,sched,started,completed,end=[selected[k] for k in names]
 sa=sched.activity_task_scheduled_event_attributes
 aa=started.activity_task_started_event_attributes
 ca=completed.activity_task_completed_event_attributes
 if not (start.workflow_execution_started_event_attributes.workflow_type.name=='NovaShopS3RecoveryWorkflow' and sa.activity_type.name=='v3_novashop_s3_restore' and sa.retry_policy.maximum_attempts==aa.attempt==1 and aa.scheduled_event_id==sched.event_id and ca.scheduled_event_id==sched.event_id and ca.started_event_id==started.event_id):raise ValueError('foreign history')
 encoded=[e.SerializeToString(deterministic=True).hex() for e in events]
 if not 0<len(events)<=100 or sum(map(len,encoded))>4194304:raise ValueError('history bound')
 print(json.dumps({'classification':'NOVASHOP_TEMPORAL_SERVER_HISTORY','workflow_id':sys.argv[1],'activity_attempt':aa.attempt,'maximum_attempts':sa.retry_policy.maximum_attempts,'history_event_count':len(events),'history_sha256':hashlib.sha256(json.dumps(encoded,sort_keys=True,separators=(',',':')).encode()).hexdigest(),'event_ids':{k:v.event_id for k,v in selected.items()},'result':result,'production_authorized':False},separators=(',',':')))
try:
 asyncio.run(main())
except asyncio.TimeoutError:
 sys.exit(75)
"""
class WorkerHistoryReadTimeout(TimeoutError):
    """The one Worker submission was confirmed; Temporal readback timed out."""
    def __init__(self, submission):
        super().__init__("Temporal history readback timed out after accepted submission")
        self.submission = submission


def execute_worker(identity,rid,args):
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid))
    submitted=call_worker(identity,"POST","/api/v3/lab/novashop-s3/autonomous-start/"+rid,args)
    require(submitted=={"workflow_id":rid,"run_id":rid,"executor":"temporal","classification":"V3_NOVASHOP_S3_WORKER_SUBMITTED","production_authorized":False})
    # Only the read of the already submitted workflow may be retried.
    # Do not repeat the POST, consume another admission or start an activity.
    command=["docker","exec",identity["container_id"],"python","-c",HISTORY_SCRIPT,rid]
    for attempt in range(2):
        require(worker_identity()==identity)
        try:
            raw=subprocess.check_output(command,timeout=45)
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as exc:
            if isinstance(exc,subprocess.CalledProcessError) and exc.returncode!=75:
                raise
            if attempt==1:
                raise WorkerHistoryReadTimeout(submitted) from exc
        else:
            require(len(raw)<=65536)
            return submitted,json.loads(raw)
    raise AssertionError("unreachable history read")
