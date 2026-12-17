"""Dedicated single-attempt product Worker activity for disposable LAB."""
import asyncio
import os
from temporalio import activity
from worker.v3_e17_activity import enabled,canonical_run,read_json
from worker.v3_autonomous_contract import PROFILE,WORKFLOW,ACTIVITY,require,validate_admission,validate_result

def autonomous_enabled():
    return enabled() and os.environ.get("AIOPS_LAB_AUTONOMY_PROFILE")==PROFILE

def reset_autonomous(rid,args):
    require(autonomous_enabled())
    validate_admission(args)
    run=canonical_run(rid)
    receipt=read_json("e17-target",816,"POST","/internal/e17/autonomous-reset",
        os.environ["V3_E17_ACTIVITY_TOKEN"],{"workflow_id":rid,**args},timeout=25)
    validate_result(receipt,run,args)
    require(canonical_run(rid)==run)
    return receipt

@activity.defn(name=ACTIVITY)
async def autonomous_reset(args:dict)->dict:
    info=activity.info()
    require(autonomous_enabled() and info.attempt==1 and info.workflow_type==WORKFLOW
        and info.task_queue=="aiops-v3-boundary")
    return await asyncio.to_thread(reset_autonomous,info.workflow_id,args)
