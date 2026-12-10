"""Private native Temporal composition for a single live E33 LAB owner.

Register only in the process owning the disposable target. No public route,
generic command, production access, or retries after an ambiguous effect.
"""
from datetime import timedelta
from temporalio import activity,workflow
from temporalio.common import RetryPolicy

QUEUE="aiops-e33-private-owner"
WORKFLOW="N8nE33RecoveryWorkflow"
RESTORE="v3_n8n_e33_restore"
VERIFY="v3_n8n_e33_verify"

@workflow.defn(name=WORKFLOW)
class N8nE33RecoveryWorkflow:
    @workflow.run
    async def run(self,args:dict)->dict:
        action=await workflow.execute_activity(RESTORE,args,
            start_to_close_timeout=timedelta(seconds=30),
            schedule_to_close_timeout=timedelta(seconds=45),
            retry_policy=RetryPolicy(maximum_attempts=1))
        verification=await workflow.execute_activity(VERIFY,
            {"admission_id":args["admission_id"]},
            start_to_close_timeout=timedelta(seconds=10),
            schedule_to_close_timeout=timedelta(seconds=20),
            retry_policy=RetryPolicy(maximum_attempts=1))
        return {"action":action,"verification":verification,
                "production_authorized":False,"learn_eligible":False}

class E33Activities:
    def __init__(self,owner):
        from n8n_enterprise_execution_owner import N8nExecutionOwner
        if type(owner) is not N8nExecutionOwner:
            raise ValueError("private E33 owner required")
        self.owner=owner

    def _scope(self):
        info=activity.info()
        if (info.attempt!=1 or info.workflow_type!=WORKFLOW
                or info.task_queue!=QUEUE or info.workflow_id!=self.owner.run_id):
            raise ValueError("foreign Temporal execution")
        return info.workflow_id

    @activity.defn(name=RESTORE)
    def restore(self,args:dict)->dict:
        return self.owner.execute(args,workflow_id=self._scope())

    @activity.defn(name=VERIFY)
    def verify(self,args:dict)->dict:
        self._scope()
        if type(args) is not dict or set(args)!={"admission_id"}:
            raise ValueError("invalid verification identity")
        return self.owner.verify_local(args["admission_id"])

def private_worker(client,owner,executor):
    """Deployment-owned worker; the caller retains owner lifetime and executor."""
    from temporalio.worker import Worker
    activities=E33Activities(owner)
    # A unique queue per Run would require matching workflow routing.
    # This fixed private queue is restricted to one active owner per deployment.
    return Worker(client,task_queue=QUEUE,workflows=[N8nE33RecoveryWorkflow],
                  activities=[activities.restore,activities.verify],
                  activity_executor=executor,max_concurrent_activities=1)
