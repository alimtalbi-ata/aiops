"""Non-mutating production Temporal workflow; no LAB actions imported."""
from datetime import timedelta
from temporalio import workflow
from temporalio.common import RetryPolicy


@workflow.defn
class ProductionReadinessWorkflow:
    @workflow.run
    async def run(self, deployment_id: str) -> dict:
        if not deployment_id or len(deployment_id) > 128:
            raise ValueError("invalid deployment identifier")
        result = await workflow.execute_activity(
            "v3_production_readiness_probe", deployment_id,
            result_type=dict,
            start_to_close_timeout=timedelta(seconds=10),
            schedule_to_close_timeout=timedelta(seconds=15),
            retry_policy=RetryPolicy(maximum_attempts=1),
        )
        return {
            "deployment_id": deployment_id,
            "probe": result,
            "execution_enabled": False,
            "remediation_attempts": 0,
        }
