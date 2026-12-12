"""Hosted QA workflow, distinct from the installed product Worker."""
from datetime import timedelta
from temporalio import workflow
from temporalio.common import RetryPolicy

@workflow.defn
class NovaShopHostedQARecoveryWorkflow:
    @workflow.run
    async def run(self, admission:dict)->dict:
        return await workflow.execute_activity("novashop_hosted_qa_restore",admission,result_type=dict,
            start_to_close_timeout=timedelta(seconds=20),schedule_to_close_timeout=timedelta(seconds=25),
            retry_policy=RetryPolicy(maximum_attempts=1))
