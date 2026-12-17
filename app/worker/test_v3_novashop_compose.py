"""Only the new LAB registration and Temporal attempt boundary."""
from dataclasses import replace
import os
import unittest
from unittest.mock import patch

from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment

from worker import v3_novashop_compose as compose
from worker import v3_novashop_transport as transport


class ComposeBoundary(unittest.IsolatedAsyncioTestCase):
    def test_s3_image_reference_rejects_malformed_digest(self):
        transport.validate_image("chrislusf/seaweedfs:4.54")
        transport.validate_image("chrislusf/seaweedfs:4.54@sha256:" + "a" * 64)
        for image in (
            "chrislusf/seaweedfs:4.54@anything",
            "chrislusf/seaweedfs:4.54@sha256:abc",
            "chrislusf/seaweedfs:4.54@sha256:" + "g" * 64,
            "chrislusf/seaweedfs:4x54@sha256:" + "a" * 64,
        ):
            with self.subTest(image=image), self.assertRaises(Exception):
                transport.validate_image(image)

    def test_explicit_lab_and_separate_credentials(self):
        env = dict(AIOPS_V3_ENVIRONMENT="LAB", AIOPS_V3_BOUNDARY="1",
                   CORE_URL="http://core:810", TEMPORAL_ADDRESS="temporal:7233",
                   AIOPS_LAB_AUTONOMY_PROFILE=compose.PROFILE, AIOPS_INTERNAL_TOKEN="a" * 64,
                   V3_NOVASHOP_COMPOSE_ACTIVITY_TOKEN="b" * 64,
                   V3_NOVASHOP_COMPOSE_READBACK_TOKEN="c" * 64,
                   AIOPS_V3_NOVASHOP_COMPOSE_TARGET="http://novashop-compose-owner:18190")
        with patch.dict(os.environ, env, clear=True):
            self.assertTrue(compose.configured())
            for override in (dict(AIOPS_V3_ENVIRONMENT="PRODUCTION"),
                             dict(AIOPS_V3_ENVIRONMENT=""),
                             dict(V3_NOVASHOP_COMPOSE_READBACK_TOKEN="b" * 64),
                             dict(AIOPS_V3_NOVASHOP_TARGET="http://novashop-target:18190")):
                with self.subTest(field=next(iter(override))), patch.dict(os.environ, override):
                    self.assertFalse(compose.configured())

    async def test_no_retry_or_foreign_activity_reaches_transport(self):
        env = ActivityEnvironment()
        valid = replace(env.info, activity_type=compose.ACTIVITY, workflow_type=compose.WORKFLOW,
                        task_queue="aiops-v3-boundary", workflow_id="RUN-" + "A" * 16)
        args = dict(admission_id="LAB-" + "1" * 32, review_id="NSP-" + "2" * 32,
                    admission_sha256="3" * 64, plan_sha256="4" * 64)
        with patch.object(compose, "transport") as adapter:
            for override in (dict(attempt=2), dict(workflow_type="NovaShopS3RecoveryWorkflow"),
                             dict(is_local=True), dict(task_queue="foreign"),
                             dict(workflow_namespace="foreign")):
                env.info = replace(valid, **override)
                with self.subTest(field=next(iter(override))), self.assertRaises(ApplicationError) as err:
                    await env.run(compose.restore, args)
                self.assertTrue(err.exception.non_retryable)
            adapter.assert_not_called()

    async def test_workflow_schedules_once_and_refuses_retry(self):
        from unittest.mock import AsyncMock
        from worker import v3_boundary_workflow as boundary

        args = dict(admission_id="LAB-" + "1" * 32, review_id="NSP-" + "2" * 32,
                    admission_sha256="3" * 64, plan_sha256="4" * 64)
        workflow = boundary.NovaShopS3ComposeRecoveryWorkflow()
        with patch.object(boundary.workflow, "info") as info, patch.object(
                boundary.workflow, "execute_activity", new_callable=AsyncMock) as execute:
            info.return_value.attempt = 1
            execute.return_value = {"classification": "TEST_ONLY"}
            self.assertEqual(await workflow.run(args), execute.return_value)
            self.assertEqual(execute.await_args.args, (compose.ACTIVITY, args))
            self.assertEqual(execute.await_args.kwargs["retry_policy"].maximum_attempts, 1)
            info.return_value.attempt = 2
            with self.assertRaises(ApplicationError) as err:
                await workflow.run(args)
            self.assertTrue(err.exception.non_retryable)
            execute.assert_awaited_once()

    async def test_uncertain_dispatch_does_not_repeat_or_leak_owner_response(self):
        env = ActivityEnvironment()
        env.info = replace(env.info, activity_type=compose.ACTIVITY, workflow_type=compose.WORKFLOW,
                           workflow_namespace="default", attempt=1, is_local=False,
                           task_queue="aiops-v3-boundary", workflow_id="RUN-" + "A" * 16)
        args = dict(admission_id="LAB-" + "1" * 32, review_id="NSP-" + "2" * 32,
                    admission_sha256="3" * 64, plan_sha256="4" * 64)
        with patch.object(compose, "transport") as adapter:
            execute = adapter.return_value.execute_transport
            execute.side_effect = TimeoutError("private owner response")
            with self.assertRaises(ApplicationError) as err:
                await env.run(compose.restore, args)
            execute.assert_called_once()
            self.assertEqual(execute.call_args.args, (env.info.workflow_id, args))
            self.assertTrue(err.exception.non_retryable)
            self.assertNotIn("private owner response", str(err.exception))
