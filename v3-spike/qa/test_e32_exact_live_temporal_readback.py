"""Temporal SDK integration test of the E32 read-only proof path.

The test server executes only a receipt echo, never product Worker or actions.
"""
from datetime import timedelta
import unittest

from temporalio import activity, workflow
from temporalio.common import RetryPolicy, WorkflowIDReusePolicy
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from dependency_cache_temporal_readback import read_completed_temporal, temporal_history_proof, verify_execution
from dependency_component_archive import digest

RID="RUN-F17E000000000001"
QUEUE="e32-readback-echo-only"
FIXTURE={"classification":"SYNTHETIC_RECEIPT_ECHO_ONLY","production_authorized":False,
         "executed_on_host":False,"action_authorized":False,"fixture_id":"e32-temporal-readback"}


@activity.defn(name="v3_dependency_autonomous_restore")
async def echo_receipt(_):
    return FIXTURE


@workflow.defn(name="DependencyAutonomousRecoveryWorkflow")
class ReceiptEcho:
    @workflow.run
    async def run(self, envelope:dict)->dict:
        return await workflow.execute_activity("v3_dependency_autonomous_restore",envelope,
            start_to_close_timeout=timedelta(seconds=5),retry_policy=RetryPolicy(maximum_attempts=1))


class NativeTemporalReadback(unittest.IsolatedAsyncioTestCase):
    async def test_real_history_matches_driver_and_private_reader(self):
        async with await WorkflowEnvironment.start_time_skipping() as env:
            async with Worker(env.client,task_queue=QUEUE,workflows=[ReceiptEcho],activities=[echo_receipt]):
                handle=await env.client.start_workflow(ReceiptEcho.run,{"fixture":True},id=RID,task_queue=QUEUE,
                    execution_timeout=timedelta(seconds=30),id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE)
                pin=handle.result_run_id
                self.assertRegex(pin,r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
                # Driver first reads result then fetches the exact pinned history.
                first=env.client.get_workflow_handle(RID,run_id=pin)
                result=await first.result(follow_runs=False)
                history=await first.fetch_history()
                self.assertEqual(result,FIXTURE)
                start=history.events[0].workflow_execution_started_event_attributes
                self.assertEqual(start.original_execution_run_id,pin,"original execution pin differs")
                self.assertEqual(start.first_execution_run_id,pin,"first execution pin differs")
                verify_execution(history,RID,pin)
                expected={**temporal_history_proof(RID,result,history),"temporal_run_id":pin}
            # No worker is present during either read; the server can only return stored history.
            observed,proof=await read_completed_temporal(env.client,RID,pin,digest(FIXTURE))
            self.assertEqual(observed,FIXTURE)
            self.assertEqual(proof,expected)
            self.assertEqual(proof["activity_attempt"],1)
            with self.assertRaisesRegex(ValueError,"completed workflow result differs"):
                await read_completed_temporal(env.client,RID,pin,"0"*64)
            later=await env.client.get_workflow_handle(RID,run_id=pin).fetch_history()
            self.assertEqual(temporal_history_proof(RID,FIXTURE,later),temporal_history_proof(RID,FIXTURE,history))


if __name__=="__main__":
    unittest.main()
