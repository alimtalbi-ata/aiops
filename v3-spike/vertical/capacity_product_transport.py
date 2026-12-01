"""Fixed internal product transport for bounded capacity LAB deployments.

No CI entrypoint, target provisioning, caller-supplied host/command, or automatic
retry. Deployment must independently attest the network, installed images and
owned fixture before using this adapter. It does not grant production authority.
"""
import asyncio,http.client,json,os
from copy import deepcopy
from temporalio.api.enums.v1 import EventType
from temporalio.client import Client
from worker.v3_e17_activity import read_json
from worker.v3_autonomous_contract import (CAPACITY_PROFILE,CAPACITY_WORKFLOW,
    CAPACITY_ACTIVITY,validate_admission,validate_capacity_result,match,require)
from capacity_target_owner import CapacityOwner,serve_capacity
from enterprise_context import digest

ROLES=tuple("V3_CAPACITY_"+r+"_TOKEN" for r in ("ISSUER","CONSUMER","CONTEXT","READBACK","ACTIVITY"))

def deployment_roles(env):
    """Explicit role snapshot; validate before any I/O and avoid ambient discovery."""
    require(env.get("AIOPS_LAB_AUTONOMY_PROFILE")==CAPACITY_PROFILE)
    internal=env.get("AIOPS_INTERNAL_TOKEN")
    require(isinstance(internal,str) and 32<=len(internal)<=256
            and all(33<=ord(ch)<=126 for ch in internal))
    tokens=[env.get(k) for k in ROLES]
    require(all(match(v,r"[a-f0-9]{64}") for v in tokens) and len(set(tokens+[internal]))==6)
    return {**dict(zip(ROLES,tokens)),"AIOPS_INTERNAL_TOKEN":internal,
            "AIOPS_LAB_AUTONOMY_PROFILE":CAPACITY_PROFILE}

def readback_token(env):
    """Validate the least-privilege verifier separately from action admission.

    A full action deployment still needs all five distinct credentials. A
    dedicated readback container must not need any write credentials.
    """
    if any(key in env for key in ROLES if key!="V3_CAPACITY_READBACK_TOKEN"):
        return deployment_roles(env)["V3_CAPACITY_READBACK_TOKEN"]
    require(env.get("AIOPS_LAB_AUTONOMY_PROFILE") in (None,CAPACITY_PROFILE))
    internal=env.get("AIOPS_INTERNAL_TOKEN")
    token=env.get("V3_CAPACITY_READBACK_TOKEN")
    require(isinstance(internal,str) and 32<=len(internal)<=256
            and all(33<=ord(ch)<=126 for ch in internal))
    require(match(token,r"[a-f0-9]{64}") and token!=internal)
    return token

def policy_readback(ident,*,env):
    token=readback_token(env)
    require(match(ident,r"LAB-[a-f0-9]{32}"))
    return read_json("policy",813,"GET","/internal/capacity/admissions/"+ident,token)

async def collect(rid,args):
    require(match(rid,r"RUN-[A-F0-9]{16}"));validate_admission(args)
    client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=5)
    handle=client.get_workflow_handle(rid)
    receipt=await asyncio.wait_for(handle.result(),timeout=50)
    history=await asyncio.wait_for(handle.fetch_history(),timeout=5)
    starts=[e.workflow_execution_started_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED]
    scheduled=[e.activity_task_scheduled_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED]
    started=[e.activity_task_started_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED]
    completed=[e.activity_task_completed_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED]
    terminal=[e.workflow_execution_completed_event_attributes for e in history.events if e.event_type==EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED]
    require(history.workflow_id==rid and len(starts)==len(scheduled)==len(started)==len(completed)==len(terminal)==1)
    require(starts[0].workflow_type.name==CAPACITY_WORKFLOW and scheduled[0].activity_type.name==CAPACITY_ACTIVITY)
    require(scheduled[0].retry_policy.maximum_attempts==started[0].attempt==1)
    require(await client.data_converter.decode(starts[0].input.payloads)==[args])
    require(await client.data_converter.decode(scheduled[0].input.payloads)==[args])
    require(await client.data_converter.decode(completed[0].result.payloads)==[receipt])
    require(await client.data_converter.decode(terminal[0].result.payloads)==[receipt])
    return receipt,{"workflow_id":rid,"workflow_type":CAPACITY_WORKFLOW,"activity_type":CAPACITY_ACTIVITY,
        "attempt":1,"history_events":len(history.events),"receipt_sha256":digest(receipt)}

def run_action(target,a,read_run,root,*,load_verified,env):
    roles=deployment_roles(env)
    require(callable(load_verified) and callable(read_run))
    a=deepcopy(a)
    p=a["plan"];rid=p["run_id"];review=p["review_id"]
    require(p["state"]=="PROPOSED" and type(p["max_attempts"]) is int and p["max_attempts"]==1)
    require(p["production_authorized"] is False and p["action_authorized"] is False and p["operational_decision"]=="DENY")
    require(load_verified(review)==a)
    owner=CapacityOwner(target=target,review_id=review,run_id=rid,context_sha256=p["target_context_sha256"],
        load_verified=load_verified,read_run=read_run,receipt_root=root,env=roles)
    with serve_capacity(owner):
        grant=read_json("policy",813,"POST","/internal/capacity/issue",roles["V3_CAPACITY_ISSUER_TOKEN"],{"review_id":review})
        args={**grant,"review_id":review,"plan_sha256":a["plan_sha256"]}
        validate_admission(args)
        submitted=read_json("worker",815,"POST","/api/v3/lab/capacity/autonomous-start/"+rid,roles["AIOPS_INTERNAL_TOKEN"],args)
        require(submitted["workflow_id"]==rid and submitted["executor"]=="temporal" and submitted["production_authorized"] is False)
        receipt,proof=asyncio.run(collect(rid,args))
        validate_capacity_result(receipt,read_run(),args,policy_readback(args["admission_id"],env=roles))
        require(json.loads((root/(receipt["receipt_id"]+".json")).read_text())==receipt)
        return receipt,proof

def prove_policy_denial(target,a,read_run,root,*,load_verified,env):
    """Actual authenticated product refusal, not just local evaluation.

    Require successful context delivery of the exact negative proposal:
    a disconnected owner or malformed response cannot count as this test.
    """
    roles=deployment_roles(env)
    require(callable(load_verified) and callable(read_run))
    p=a["plan"];review=p["review_id"];rid=p["run_id"];served=[]
    require(p["state"]=="ESCALATE" and p["lab_action"] is None)
    class ObservedOwner(CapacityOwner):
        def input(self,ident):
            result=super().input(ident)
            served.append(digest(result))
            return result
    owner=ObservedOwner(target=target,review_id=review,run_id=rid,context_sha256=p["target_context_sha256"],
        load_verified=load_verified,read_run=read_run,receipt_root=root,env=roles)
    before=sorted(p.name for p in root.glob("ACT-*.json"))
    with serve_capacity(owner):
        conn=http.client.HTTPConnection("policy",813,timeout=10)
        try:
            conn.request("POST","/internal/capacity/issue",body=json.dumps({"review_id":review}),
                headers={"Authorization":"Bearer "+roles["V3_CAPACITY_ISSUER_TOKEN"],"Content-Type":"application/json"})
            res=conn.getresponse();raw=res.read(4097)
            require(len(raw)<=4096)
            body=json.loads(raw)
            require(res.status==409 and body=={"operational_decision":"DENY","production_authorized":False})
        finally:conn.close()
    require(served==[digest(a)])
    require(target.attempts==0 and before==sorted(p.name for p in root.glob("ACT-*.json")))
    return {"http_status":409,"response":body,"verified_context_sha256":served[0],"admission_granted":False,
        "action_receipts_unchanged":True,"production_authorized":False}

