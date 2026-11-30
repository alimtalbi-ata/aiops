"""Opt-in product Worker capacity adapter; no arbitrary action or destination.

The separate target owner must authenticate the scheduled activity, consume
Policy independently, fence its incarnation and expose the persisted receipt.
No owner is provisioned by this module; absent service means failure, not retry.
"""
import asyncio,os
from copy import deepcopy
from temporalio import activity
from worker.v3_e17_activity import read_json
from worker.v3_autonomous_contract import (CAPACITY_PROFILE,CAPACITY_WORKFLOW,CAPACITY_ACTIVITY,
    validate_admission,validate_capacity_result,require,match)

def capacity_enabled():
    target=os.environ.get("V3_CAPACITY_ACTIVITY_TOKEN")
    policy=os.environ.get("V3_CAPACITY_READBACK_TOKEN")
    internal=os.environ.get("AIOPS_INTERNAL_TOKEN")
    return (os.environ.get("AIOPS_LAB_AUTONOMY_PROFILE")==CAPACITY_PROFILE
        and os.environ.get("AIOPS_V3_BOUNDARY")=="1"
        and os.environ.get("CORE_URL")=="http://core:810"
        and os.environ.get("TEMPORAL_ADDRESS")=="temporal:7233"
        and os.environ.get("AIOPS_V3_CAPACITY_TARGET")=="http://capacity-target:817"
        and match(target,r"[a-f0-9]{64}") and match(policy,r"[a-f0-9]{64}")
        and isinstance(internal,str) and 32<=len(internal)<=256
        and all(33<=ord(ch)<=126 for ch in internal)
        and len({target,policy,internal})==3)

def capacity_run(rid):
    require(capacity_enabled() and match(rid,r"RUN-[A-F0-9]{16}"))
    r=read_json("core",810,"GET","/api/runs/"+rid,os.environ["AIOPS_INTERNAL_TOKEN"])["run"]
    require(r["run_id"]==rid and r["mode"]=="DEMO" and r["scenario_id"]=="CI-INGEST"
        and r["status"]=="CREATED" and match(r["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}"))
    return r

def restore_capacity(rid,args):
    require(capacity_enabled())
    validate_admission(args)
    run=deepcopy(capacity_run(rid))
    # Exactly one mutating request. Failure/timeout is terminal for the activity.
    receipt=read_json("capacity-target",817,"POST","/internal/capacity/restore",
        os.environ["V3_CAPACITY_ACTIVITY_TOKEN"],{"workflow_id":rid,**args},timeout=25)
    proof=read_json("policy",813,"GET","/internal/capacity/admissions/"+args["admission_id"],
        os.environ["V3_CAPACITY_READBACK_TOKEN"])
    validate_capacity_result(receipt,run,args,proof)
    require(capacity_run(rid)==run)
    return receipt

@activity.defn(name=CAPACITY_ACTIVITY)
async def capacity_restore(args:dict)->dict:
    info=activity.info()
    require(capacity_enabled() and info.attempt==1 and info.workflow_type==CAPACITY_WORKFLOW
        and info.task_queue=="aiops-v3-boundary")
    return await asyncio.to_thread(restore_capacity,info.workflow_id,args)
