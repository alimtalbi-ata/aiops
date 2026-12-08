"""Temporal SDK orchestration contract with mocked service transport only."""
import os
import unittest
from unittest.mock import patch
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.client import WorkflowFailureError
from datetime import timedelta
from worker.v3_boundary_workflow import DependencyAutonomousRecoveryWorkflow
from worker.v3_dependency_activity import dependency_restore,dependency_enabled,dependency_request
from worker.v3_autonomous_contract import DEPENDENCY_PROFILE

ENV={"AIOPS_LAB_AUTONOMY_PROFILE":DEPENDENCY_PROFILE,"AIOPS_V3_BOUNDARY":"1",
     "CORE_URL":"http://core:810","TEMPORAL_ADDRESS":"temporal:7233",
     "AIOPS_V3_DEPENDENCY_TARGET":"http://dependency-target:818",
     "AIOPS_INTERNAL_TOKEN":"a"*64,"V3_DEPENDENCY_ACTIVITY_TOKEN":"b"*64,
     "V3_DEPENDENCY_READBACK_TOKEN":"c"*64}
ARGS={"admission_id":"LAB-"+"1"*32,"review_id":"PAI-"+"2"*32,
      "admission_sha256":"3"*64,"plan_sha256":"4"*64}

class RegistrationTests(unittest.TestCase):
    def test_profile_and_fixed_transport(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertFalse(dependency_enabled())
        with patch.dict(os.environ,ENV,clear=True):
            self.assertTrue(dependency_enabled())
            with patch("worker.v3_dependency_activity.read_json",return_value={}) as request:
                dependency_request("GET","/internal/dependency/plan/"+ARGS["admission_id"],None)
                self.assertEqual(request.call_args.args[:5],("dependency-target",818,"GET",
                    "/internal/dependency/plan/"+ARGS["admission_id"],"c"*64))
                dependency_request("POST","/internal/dependency/restore",ARGS)
                self.assertEqual(request.call_args.args[:5],("dependency-target",818,"POST",
                    "/internal/dependency/restore","b"*64))
                with self.assertRaises(ValueError):dependency_request("POST","/arbitrary",ARGS)
                self.assertEqual(request.call_count,2)
            for key,value in (("AIOPS_LAB_AUTONOMY_PROFILE","CAPACITY_DISPOSABLE_LAB_V1"),
                              ("AIOPS_V3_DEPENDENCY_TARGET","http://other:818"),
                              ("V3_DEPENDENCY_READBACK_TOKEN","b"*64)):
                with patch.dict(os.environ,{key:value}):self.assertFalse(dependency_enabled())

class TemporalTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_temporal_single_activity_and_failure_no_retry(self):
        with patch.dict(os.environ,ENV,clear=False):
            async with await WorkflowEnvironment.start_time_skipping() as env:
                async with Worker(env.client,task_queue="aiops-v3-boundary",
                        workflows=[DependencyAutonomousRecoveryWorkflow],activities=[dependency_restore]):
                    rid="RUN-0000000000000001"
                    calls=[]
                    def run_transport(workflow_id,args,*rest):
                        calls.append((workflow_id,args))
                        if workflow_id.endswith("2"):raise ValueError("ambiguous response")
                        return {"classification":"MOCK_TRANSPORT_RESULT","production_authorized":False}
                    with patch("worker.v3_dependency_activity.execute_dependency_transport",side_effect=run_transport):
                        handle=await env.client.start_workflow(DependencyAutonomousRecoveryWorkflow.run,ARGS,
                            id=rid,task_queue="aiops-v3-boundary",execution_timeout=timedelta(seconds=60),
                            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE)
                        self.assertEqual((await handle.result())["classification"],"MOCK_TRANSPORT_RESULT")
                        with self.assertRaises(WorkflowAlreadyStartedError):
                            await env.client.start_workflow(DependencyAutonomousRecoveryWorkflow.run,ARGS,
                                id=rid,task_queue="aiops-v3-boundary",id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE)
                        failed=await env.client.start_workflow(DependencyAutonomousRecoveryWorkflow.run,ARGS,
                            id="RUN-0000000000000002",task_queue="aiops-v3-boundary",
                            execution_timeout=timedelta(seconds=60),id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE)
                        with self.assertRaises(WorkflowFailureError):await failed.result()
                        self.assertEqual(calls,[(rid,ARGS),("RUN-0000000000000002",ARGS)])
                        for h in (handle,failed):
                            history=await h.fetch_history()
                            scheduled=[e for e in history.events if e.HasField("activity_task_scheduled_event_attributes")]
                            self.assertEqual(len(scheduled),1)
                            self.assertEqual(scheduled[0].activity_task_scheduled_event_attributes.retry_policy.maximum_attempts,1)
