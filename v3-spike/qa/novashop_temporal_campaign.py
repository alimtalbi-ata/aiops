"""Real Temporal history for the same hosted CI physical fault.
Only the hosted QA owner holds the Docker socket; no product Worker claim.
"""
import asyncio
from datetime import timedelta
import os
import re
from temporalio import activity
from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.worker import Worker
from temporalio.api.enums.v1 import EventType
from novashop_temporal_workflow import NovaShopHostedQARecoveryWorkflow

QUEUE="novashop-hosted-qa-recovery"
TYPE="NovaShopHostedQARecoveryWorkflow"
ACTIVITY="novashop_hosted_qa_restore"

async def _run(port,rid,admission,perform):
    client=await asyncio.wait_for(Client.connect("127.0.0.1:"+str(port)),timeout=5)
    @activity.defn(name=ACTIVITY)
    async def restore(args:dict)->dict:
        info=activity.info()
        if (args!=admission or info.attempt!=1 or info.workflow_id!=rid
            or info.workflow_type!=TYPE or info.task_queue!=QUEUE):
            raise ValueError("foreign Temporal QA activity")
        result=await asyncio.to_thread(perform)
        return {"result":result,"workflow_id":rid,"temporal_run_id":info.workflow_run_id,
                "activity_id":info.activity_id,"attempt":info.attempt}
    async with Worker(client,task_queue=QUEUE,workflows=[NovaShopHostedQARecoveryWorkflow],
                      activities=[restore],max_cached_workflows=0):
        handle=await client.start_workflow(NovaShopHostedQARecoveryWorkflow.run,admission,
            id=rid,task_queue=QUEUE,execution_timeout=timedelta(seconds=30),
            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE)
        result=await handle.result()
        history=await handle.fetch_history()
    events=history.events
    def select(kind): return [e for e in events if e.event_type==kind]
    scheduled=select(EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED)
    started=select(EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED)
    completed=select(EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED)
    finished=select(EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED)
    if not all(len(x)==1 for x in (scheduled,started,completed,finished)):
        raise ValueError("unexpected Temporal activity history")
    s=scheduled[0].activity_task_scheduled_event_attributes
    a=started[0].activity_task_started_event_attributes
    c=completed[0].activity_task_completed_event_attributes
    if (s.activity_type.name!=ACTIVITY or s.task_queue.name!=QUEUE
        or s.activity_id!=result["activity_id"] or s.retry_policy.maximum_attempts!=1
        or a.attempt!=1 or a.scheduled_event_id!=scheduled[0].event_id
        or c.scheduled_event_id!=scheduled[0].event_id or c.started_event_id!=started[0].event_id
        or result["workflow_id"]!=rid or result["attempt"]!=1
        or not re.fullmatch(r"[a-f0-9-]{36}",result["temporal_run_id"])):
        raise ValueError("unverified Temporal execution history")
    return {"classification":"NOVASHOP_HOSTED_QA_TEMPORAL_HISTORY",
            "workflow_id":rid,"temporal_run_id":result["temporal_run_id"],
            "workflow_type":TYPE,"activity_type":ACTIVITY,"task_queue":QUEUE,
            "scheduled_event_id":scheduled[0].event_id,"started_event_id":started[0].event_id,
            "completed_event_id":completed[0].event_id,"workflow_completed_event_id":finished[0].event_id,
            "activity_count":1,"attempt":1,"retry_maximum_attempts":1,"result":result["result"],
            "product_worker_executed":False,"production_authorized":False}

def execute_temporal(port,rid,admission,perform):
    if (os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted"
        or type(port) is not int or not 1024<=port<=65535
        or not re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
        or set(admission)!={"admission_id","admission_sha256"} or not callable(perform)):
        raise ValueError("invalid hosted Temporal QA boundary")
    return asyncio.run(_run(port,rid,admission,perform))
