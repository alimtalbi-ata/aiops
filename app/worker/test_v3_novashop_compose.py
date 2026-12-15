"""Only the new LAB registration and Temporal attempt boundary."""
from dataclasses import replace
import os
import unittest
from unittest.mock import patch

from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment

from worker import v3_novashop_compose as compose


class ComposeBoundary(unittest.IsolatedAsyncioTestCase):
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
