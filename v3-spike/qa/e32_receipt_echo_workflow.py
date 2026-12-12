from datetime import timedelta
from temporalio import workflow
from temporalio.common import RetryPolicy

@workflow.defn(name="DependencyAutonomousRecoveryWorkflow")
class ReceiptEcho:
    @workflow.run
    async def run(self, envelope:dict)->dict:
        return await workflow.execute_activity("v3_dependency_autonomous_restore",envelope,
            start_to_close_timeout=timedelta(seconds=5),retry_policy=RetryPolicy(maximum_attempts=1))


