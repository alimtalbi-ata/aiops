"""Hosted runner bridge identity and real Temporal history for E34 Worker LAB."""
import hashlib
import http.client
import ipaddress
import json
import os
import re
import subprocess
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

def call_worker(identity,method,path,body=None):
    require(method in ("GET","POST") and (path=="/health" or re.fullmatch(r"/api/v3/lab/novashop-s3/autonomous-start/RUN-[A-F0-9]{16}",path)))
    conn=http.client.HTTPConnection(identity["worker_ip"],815,timeout=5)
    try:
        conn.request(method,path,body=None if body is None else json.dumps(body),
                     headers={"Authorization":"Bearer "+os.environ["V3_LAB_TOKEN"],"Content-Type":"application/json"})
        with conn.getresponse() as r:
            raw=r.read(65537);require(r.status==200 and len(raw)<=65536)
        return json.loads(raw)
    finally:conn.close()

HISTORY_SCRIPT="""import asyncio,hashlib,json,sys
from temporalio.client import Client
async def main():
 c=await Client.connect('temporal:7233')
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
asyncio.run(main())
"""
def execute_worker(identity,rid,args):
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid))
    submitted=call_worker(identity,"POST","/api/v3/lab/novashop-s3/autonomous-start/"+rid,args)
    require(submitted=={"workflow_id":rid,"run_id":rid,"executor":"temporal","classification":"V3_NOVASHOP_S3_WORKER_SUBMITTED","production_authorized":False})
    raw=subprocess.check_output(["docker","exec",identity["container_id"],"python","-c",HISTORY_SCRIPT,rid],timeout=35)
    require(len(raw)<=65536)
    return submitted,json.loads(raw)
