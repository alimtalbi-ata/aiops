"""Use actual product SDK and HTTP route; do not claim a running Temporal server."""
import asyncio
import os
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock,patch
from datetime import timedelta
from fastapi import HTTPException
from worker import v3_enterprise_proxy_activity as a
from worker.v3_boundary_workflow import EnterpriseProxyAutonomousRecoveryWorkflow
from worker import v3_boundary as boundary
from worker.v3_e17_activity import LabHTTPResponseError
from enterprise_proxy_campaign_diagnostics import failure_details

ENV={"AIOPS_LAB_AUTONOMY_PROFILE":"ENTERPRISE_DISPOSABLE_PROXY_LAB_V1",
     "AIOPS_V3_BOUNDARY":"1","CORE_URL":"http://core:810","TEMPORAL_ADDRESS":"temporal:7233",
     "AIOPS_V3_ENTERPRISE_PROXY_TARGET":"http://enterprise-proxy-target:818",
     "V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN":"a"*64,"V3_ENTERPRISE_PROXY_READBACK_TOKEN":"b"*64,
     "AIOPS_INTERNAL_TOKEN":"c"*64}
RID="RUN-"+"A"*16
ARGS={"admission_id":"LAB-"+"a"*32,"admission_sha256":"b"*64,
      "review_id":"EPAI-"+"c"*32,"plan_sha256":"d"*64}


class WorkerProfileTests(unittest.TestCase):
    def test_profile_disabled_unless_exact(self):
        with patch.dict(os.environ,{},clear=True):self.assertFalse(a.enterprise_proxy_enabled())
        with patch.dict(os.environ,ENV,clear=True):
            self.assertTrue(a.enterprise_proxy_enabled())
            for key,bad in (("AIOPS_LAB_AUTONOMY_PROFILE","E32_DISPOSABLE_DEPENDENCY_LAB_V1"),
                            ("AIOPS_V3_ENTERPRISE_PROXY_TARGET","http://localhost:818"),
                            ("V3_ENTERPRISE_PROXY_READBACK_TOKEN","a"*64),
                            ("AIOPS_V3_BOUNDARY","0")):
                with patch.dict(os.environ,{key:bad}):self.assertFalse(a.enterprise_proxy_enabled())

    def test_fixed_transport_credentials(self):
        with patch.dict(os.environ,ENV,clear=True),patch.object(a,"read_json",return_value={}) as read:
            a.enterprise_proxy_request("GET","/internal/enterprise-proxy/receipt/"+ARGS["admission_id"],None)
            self.assertEqual(read.call_args.args[:5],("enterprise-proxy-target",818,"GET",
                             "/internal/enterprise-proxy/receipt/"+ARGS["admission_id"],"b"*64))
            a.enterprise_proxy_request("POST","/internal/enterprise-proxy/restore",ARGS)
            self.assertEqual(read.call_args.args[:5],("enterprise-proxy-target",818,"POST",
                             "/internal/enterprise-proxy/restore","a"*64))
            with self.assertRaises(ValueError):a.enterprise_proxy_request("POST","/internal/dependency/restore",ARGS)
            self.assertEqual(read.call_count,2)

    def test_activity_refuses_retry_and_wrong_workflow(self):
        with patch.dict(os.environ,ENV,clear=True),patch.object(a,"execute_enterprise_proxy_transport",return_value={"receipt":"fixture"}) as execute:
            info=SimpleNamespace(attempt=1,workflow_type=a.WORKFLOW,task_queue="aiops-v3-boundary",workflow_id=RID)
            with patch.object(a.activity,"info",return_value=info):
                self.assertEqual(asyncio.run(a.enterprise_proxy_restore(ARGS)),{"receipt":"fixture"})
                info.attempt=2
                with self.assertRaises(ValueError):asyncio.run(a.enterprise_proxy_restore(ARGS))
                info.attempt=1;info.workflow_type="Other"
                with self.assertRaises(ValueError):asyncio.run(a.enterprise_proxy_restore(ARGS))
            execute.assert_called_once()

    def test_workflow_one_attempt(self):
        with patch("worker.v3_boundary_workflow.workflow.execute_activity",new_callable=AsyncMock) as call:
            call.return_value={"receipt":"fixture"}
            self.assertEqual(asyncio.run(EnterpriseProxyAutonomousRecoveryWorkflow().run(ARGS)),call.return_value)
            self.assertEqual(call.call_args.args,(a.ACTIVITY,ARGS))
            self.assertEqual(call.call_args.kwargs["retry_policy"].maximum_attempts,1)
            self.assertEqual(call.call_args.kwargs["schedule_to_close_timeout"],timedelta(seconds=45))

    def test_submission_profile_auth_and_run_binding(self):
        with patch.dict(os.environ,ENV,clear=True),patch.object(boundary,"enterprise_proxy_run") as core,patch.object(boundary,"ready",new_callable=AsyncMock) as ready:
            start=AsyncMock(return_value=SimpleNamespace(id=RID))
            ready.return_value=SimpleNamespace(start_workflow=start)
            auth="Bearer "+boundary.TOKEN
            with patch.dict(os.environ,{"AIOPS_LAB_AUTONOMY_PROFILE":"disabled"}):
                with self.assertRaises(HTTPException) as e:asyncio.run(boundary.enterprise_proxy_start(RID,ARGS,auth))
                self.assertEqual(e.exception.status_code,404)
            with self.assertRaises(HTTPException) as e:asyncio.run(boundary.enterprise_proxy_start(RID,ARGS,"wrong"))
            self.assertEqual(e.exception.status_code,401)
            with self.assertRaises(HTTPException) as e:asyncio.run(boundary.enterprise_proxy_start(RID,{**ARGS,"command":"bad"},auth))
            self.assertEqual(e.exception.status_code,422)
            start.assert_not_called();core.assert_not_called()
            got=asyncio.run(boundary.enterprise_proxy_start(RID,ARGS,auth))
            self.assertEqual(got["classification"],"V3_ENTERPRISE_PROXY_WORKER_SUBMITTED")
            self.assertFalse(got["production_authorized"])
            core.assert_called_once_with(RID)
            self.assertEqual(start.call_args.kwargs["id"],RID)
            self.assertEqual(start.call_args.kwargs["id_reuse_policy"].name,"REJECT_DUPLICATE")
            self.assertEqual(start.call_args.kwargs["task_queue"],"aiops-v3-boundary")

    def test_submission_rejections_are_distinct_and_never_resubmit(self):
        with patch.dict(os.environ,ENV,clear=True),patch.object(boundary,"enterprise_proxy_run") as core,patch.object(boundary,"ready",new_callable=AsyncMock) as ready:
            start=AsyncMock()
            ready.return_value=SimpleNamespace(start_workflow=start)
            auth="Bearer "+boundary.TOKEN
            core.side_effect=ValueError("private Core failure")
            with self.assertRaises(HTTPException) as e:
                asyncio.run(boundary.enterprise_proxy_start(RID,ARGS,auth))
            self.assertEqual(e.exception.status_code,422)
            ready.assert_not_called();start.assert_not_called()
            core.side_effect=None
            ready.side_effect=HTTPException(503,"unavailable")
            with self.assertRaises(HTTPException) as e:
                asyncio.run(boundary.enterprise_proxy_start(RID,ARGS,auth))
            self.assertEqual(e.exception.status_code,503)
            start.assert_not_called()
            ready.side_effect=None
            start.side_effect=boundary.WorkflowAlreadyStartedError(RID,a.WORKFLOW)
            with self.assertRaises(HTTPException) as e:
                asyncio.run(boundary.enterprise_proxy_start(RID,ARGS,auth))
            self.assertEqual(e.exception.status_code,409)
            start.assert_awaited_once()

    def test_real_transport_exception_status_is_preserved(self):
        for status in (401,404,409,422,503):
            with self.subTest(status=status):
                self.assertEqual(failure_details(LabHTTPResponseError(status),LabHTTPResponseError),
                                 {"result":"REFUSED_OR_FAILED","error_type":"LabHTTPResponseError","http_status":status})


if __name__=="__main__":
    unittest.main()
