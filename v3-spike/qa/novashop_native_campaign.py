"""Native Policy/Worker/Temporal integration for the existing hosted Redis fault."""
import asyncio
from contextlib import closing
import http.client
import json
import os
from pathlib import Path
import sqlite3
import time
from threading import Thread
from temporalio.client import Client
from temporalio.api.enums.v1 import EventType
from enterprise_context import digest
from novashop_lab import collect,fresh_records
from novashop_native_owner import NativeOwner,unix_server,PREFIX

def local_request(port,method,path,token,body=None,expected=200):
    if type(port) is not int or not 1024<=port<=65535:raise ValueError("invalid LAB loopback port")
    with closing(http.client.HTTPConnection("127.0.0.1",port,timeout=12)) as c:
        c.request(method,path,body=None if body is None else json.dumps(body),
                  headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        r=c.getresponse();raw=r.read(65537)
        if r.status!=expected or len(raw)>65536:raise ValueError("native LAB HTTP status "+str(r.status))
        return json.loads(raw)

async def read_history(port,rid,expected=None):
    client=await asyncio.wait_for(Client.connect("127.0.0.1:"+str(port)),timeout=5)
    handle=client.get_workflow_handle(rid)
    effect=await asyncio.wait_for(handle.result(),timeout=40)
    history=await asyncio.wait_for(handle.fetch_history(),timeout=5)
    if expected is not None and effect!=expected:raise ValueError("native Temporal result mismatch")
    r=effect["record"]
    def events(kind):return [e for e in history.events if e.event_type==kind]
    begin=events(EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED)
    scheduled=events(EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED)
    started=events(EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED)
    completed=events(EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED)
    finished=events(EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED)
    if not all(len(x)==1 for x in (begin,scheduled,started,completed,finished)):
        raise ValueError("unexpected native Temporal history")
    b=begin[0].workflow_execution_started_event_attributes
    s=scheduled[0].activity_task_scheduled_event_attributes
    a=started[0].activity_task_started_event_attributes
    c=completed[0].activity_task_completed_event_attributes
    if (b.workflow_type.name!="NovaShopProductRecoveryWorkflow" or b.task_queue.name!="aiops-v3-boundary"
        or b.original_execution_run_id!=r["temporal_run_id"]
        or s.activity_type.name!="v3_novashop_redis_restore" or s.task_queue.name!="aiops-v3-boundary"
        or s.retry_policy.maximum_attempts!=1 or a.attempt!=1 or not a.identity.startswith("aiops-v3-")
        or a.scheduled_event_id!=scheduled[0].event_id or c.scheduled_event_id!=scheduled[0].event_id
        or c.started_event_id!=started[0].event_id or r["run_id"]!=rid
        or r["classification"]!="NOVASHOP_NATIVE_OWNER_EFFECT" or digest(r)!=effect["effect_sha256"]):
        raise ValueError("unverified native Worker history")
    return {"classification":"NOVASHOP_NATIVE_TEMPORAL_HISTORY","workflow_id":rid,
            "temporal_run_id":r["temporal_run_id"],"workflow_type":b.workflow_type.name,
            "activity_type":s.activity_type.name,"task_queue":s.task_queue.name,
            "worker_identity":a.identity,"scheduled_event_id":scheduled[0].event_id,
            "started_event_id":started[0].event_id,"completed_event_id":completed[0].event_id,
            "workflow_completed_event_id":finished[0].event_id,"activity_count":1,"attempt":1,
            "retry_maximum_attempts":1,"result":effect,"product_worker_executed":True,
            "production_authorized":False}

def qualify_native(root,preflight,candidate,renewal,ledger,receipt,canonical,owner,prometheus_port,*,effect_callbacks,temporal_port):
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise ValueError("isolated hosted CI required")
    root=Path(root);rid=candidate["run_id"];review_id=receipt["review_id"]
    tokens={"context":os.environ["V3_NOVASHOP_POLICY_CONTEXT_TOKEN"],"read":os.environ["V3_NOVASHOP_OWNER_READ_TOKEN"],
            "action":os.environ["V3_NOVASHOP_OWNER_ACTION_TOKEN"]}
    policy_port=int(os.environ["V3_NATIVE_POLICY_PORT"]);worker_port=int(os.environ["V3_NATIVE_WORKER_PORT"])
    owner_db=root/"novashop-owner.sqlite3"
    fd=os.open(owner_db,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600);os.close(fd)
    def connect():return sqlite3.connect(owner_db)
    def load(ident):
        if ident!=review_id:raise ValueError("foreign owner review")
        return {"preflight":preflight,"candidate":candidate,"renewal":renewal,
                "ledger":ledger.read_novashop_redis(ident,canonical,rid),
                "review_completed_at":receipt["review_completed_at"]}
    def target():
        first=owner()
        db=collect("NOVASHOP_POSTGRES_DOWN",prometheus_port);redis=collect("NOVASHOP_REDIS_DOWN",prometheus_port)
        now=time.time();fresh_records(redis,clock=lambda:now)
        if (redis["value"]!=0 or db["value"]!=1 or db["triggered"] is not False
            or min(redis["oldest_sample_at"],db["oldest_sample_at"])<receipt["review_completed_at"]
            or not 0<=now-db["observed_at"]<=20 or not 0<=now-db["oldest_sample_at"]<=20
            or owner()!=first):raise ValueError("physical dependency boundary changed")
        return first
    def read_policy(aid):
        return local_request(policy_port,"GET",PREFIX+"admission/"+aid,os.environ["V3_NOVASHOP_POLICY_OWNER_READ_TOKEN"])
    service=NativeOwner(tokens=tokens,load=load,read_target=target,read_policy=read_policy,connect=connect,
                        inspect_service=effect_callbacks[0],docker=effect_callbacks[1])
    path=Path(os.environ["V3_ROOT"])/"owner-socket"/"owner.sock"
    with unix_server(path,service) as server:
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            admission=local_request(policy_port,"POST",PREFIX+"issue",os.environ["V3_NOVASHOP_POLICY_ISSUER_TOKEN"],{"review_id":review_id})
            aid=admission["admission_id"]
            first=local_request(policy_port,"GET",PREFIX+"admission/"+aid,os.environ["V3_NOVASHOP_POLICY_TOKEN"])
            if first["consumed_at"] is not None or first["admission_sha256"]!=admission["admission_sha256"]:
                raise ValueError("native admission not freshly issued")
            submitted=local_request(worker_port,"POST","/api/v3/lab/novashop-redis/autonomous-start/"+rid,
                                    os.environ["AIOPS_CORE_TOKEN"],admission)
            if (submitted["workflow_id"]!=rid or submitted["classification"]!="V3_NOVASHOP_PRODUCT_WORKER_SUBMITTED"
                or submitted["production_authorized"] is not False):raise ValueError("native Worker submission mismatch")
            history=asyncio.run(read_history(temporal_port,rid))
            effect=service.read_effect(aid)
            final=read_policy(aid)
            if (effect!=history["result"] or final["record"]!=first["record"] or final["consumed_at"] is None
                or final["admission_sha256"]!=admission["admission_sha256"]):
                raise ValueError("native Policy or owner persistence mismatch")
            local_request(policy_port,"POST",PREFIX+"consume",os.environ["V3_NOVASHOP_POLICY_TOKEN"],
                          {**admission,"workflow_id":rid},expected=409)
            return {"classification":"NOVASHOP_NATIVE_LAB_AUTHORITY_QUALIFICATION","admission":admission,
                    "readback":final,"owner_effect":effect,"owner_effect_fence":effect["record"]["fence"],
                    "native_temporal_history":history,"duplicate_consumption_rejected":True,
                    "native_policy_service_admission":True,"product_worker_executed":True,
                    "production_authorized":False,"operational_decision":"DENY"}
        finally:
            server.shutdown();thread.join(5)
