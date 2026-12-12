"""Temporal deterministic sandbox boundary: marker-only workflow."""
from datetime import timedelta
from temporalio import workflow
from temporalio.common import RetryPolicy

@workflow.defn(name="DependencyAutonomousRecoveryWorkflow")
class Echo:
    @workflow.run
    async def run(self):
        return await workflow.execute_activity(
            "v3_dependency_autonomous_restore", start_to_close_timeout=timedelta(seconds=5),
            retry_policy=RetryPolicy(maximum_attempts=1))
