"""First isolated V3 orchestration boundary: no business stage is certified."""
from datetime import timedelta
from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ApplicationError

RETRY=RetryPolicy(initial_interval=timedelta(seconds=1),maximum_attempts=3)

@workflow.defn
class V3BoundaryWorkflow:
    @workflow.run
    async def run(self,args):
        started=await workflow.execute_activity("v3_boundary_start",args,result_type=dict,start_to_close_timeout=timedelta(seconds=10),schedule_to_close_timeout=timedelta(seconds=30),retry_policy=RETRY)
        blocked=await workflow.execute_activity("v3_boundary_block",{**args,"version":started["version"]},result_type=dict,start_to_close_timeout=timedelta(seconds=10),schedule_to_close_timeout=timedelta(seconds=30),retry_policy=RETRY)
        return {"run_id":args["run_id"],"status":blocked["status"],"final_version":blocked["version"],
                "reason":"V3_STAGE_ADAPTERS_NOT_QUALIFIED","executed_on_host":False,"production_authorized":False}

@workflow.defn
class V3ReadinessWorkflow:
    @workflow.run
    async def run(self,nonce:str)->str:
        return await workflow.execute_activity("v3_boundary_probe",nonce,result_type=str,
            start_to_close_timeout=timedelta(seconds=5),schedule_to_close_timeout=timedelta(seconds=20),
            retry_policy=RetryPolicy(maximum_attempts=1))


@workflow.defn
class E17ProductRecoveryWorkflow:
    @workflow.run
    async def run(self,approval:dict)->dict:
        return await workflow.execute_activity("v3_e17_reset_lab_http_delay",approval,result_type=dict,
            start_to_close_timeout=timedelta(seconds=30),schedule_to_close_timeout=timedelta(seconds=45),
            retry_policy=RetryPolicy(maximum_attempts=1))


@workflow.defn
class E17AutonomousRecoveryWorkflow:
    @workflow.run
    async def run(self,admission:dict)->dict:
        return await workflow.execute_activity("v3_e17_autonomous_reset",admission,result_type=dict,
            start_to_close_timeout=timedelta(seconds=35),schedule_to_close_timeout=timedelta(seconds=45),
            retry_policy=RetryPolicy(maximum_attempts=1))


@workflow.defn
class CapacityAutonomousRecoveryWorkflow:
    @workflow.run
    async def run(self,admission:dict)->dict:
        return await workflow.execute_activity("v3_capacity_autonomous_restore",admission,result_type=dict,
            start_to_close_timeout=timedelta(seconds=35),schedule_to_close_timeout=timedelta(seconds=45),
            retry_policy=RetryPolicy(maximum_attempts=1))


@workflow.defn
class DependencyAutonomousRecoveryWorkflow:
    @workflow.run
    async def run(self,admission:dict)->dict:
        return await workflow.execute_activity("v3_dependency_autonomous_restore",admission,result_type=dict,
            start_to_close_timeout=timedelta(seconds=35),schedule_to_close_timeout=timedelta(seconds=45),
            retry_policy=RetryPolicy(maximum_attempts=1))


@workflow.defn
class NovaShopS3RecoveryWorkflow:
    @workflow.run
    async def run(self,admission:dict)->dict:
        return await workflow.execute_activity("v3_novashop_s3_restore",admission,result_type=dict,
            start_to_close_timeout=timedelta(seconds=20),schedule_to_close_timeout=timedelta(seconds=25),
            retry_policy=RetryPolicy(maximum_attempts=1))


@workflow.defn
class NovaShopS3ComposeRecoveryWorkflow:
    """One bounded attempt. A lost owner reply is an uncertain outcome."""

    @workflow.run
    async def run(self, admission: dict) -> dict:
        if workflow.info().attempt != 1:
            raise ApplicationError("Compose workflow retry refused", non_retryable=True)
        return await workflow.execute_activity(
            "v3_novashop_s3_compose_restore", admission, result_type=dict,
            start_to_close_timeout=timedelta(seconds=45),
            schedule_to_close_timeout=timedelta(seconds=50),
            retry_policy=RetryPolicy(maximum_attempts=1),
        )
