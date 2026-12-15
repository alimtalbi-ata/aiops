"""Focused contract tests: production readiness never admits LAB actions."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from fastapi import HTTPException
from worker import v3_production_runtime as runtime


class ProductionRuntimeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.env = {
            "AIOPS_V3_ENVIRONMENT": "PRODUCTION",
            "AIOPS_V3_DEPLOYMENT_ID": "prod-example",
            "CORE_URL": "https://core.example.invalid",
            "TEMPORAL_ADDRESS": "temporal.example.invalid:7233",
            "AIOPS_V3_TEMPORAL_TLS": "1",
            "AIOPS_INTERNAL_TOKEN": "x" * 32,
        }

    def test_temporal_tls_required(self):
        with self.assertRaises(ValueError):
            runtime.settings(dict(self.env, AIOPS_V3_TEMPORAL_TLS="0"))

    def test_explicit_environment(self):
        env = dict(self.env, AIOPS_V3_ENVIRONMENT="LAB")
        with self.assertRaises(ValueError):
            runtime.settings(env)

    def test_no_lab_temporal_endpoint(self):
        env = dict(self.env, TEMPORAL_ADDRESS="temporal:7233")
        with self.assertRaises(ValueError):
            runtime.settings(env)

    def test_rejects_malformed_core_origin(self):
        for url in ("https://", "https://core.example.invalid:99999",
                    "https://core.example.invalid/path", "https://user@core.example.invalid",
                    "https://core.example.invalid?token=leak"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                runtime.settings(dict(self.env, CORE_URL=url))

    def test_rejects_malformed_temporal_address(self):
        for address in ("temporal.example.invalid", "temporal.example.invalid:0",
                        "temporal.example.invalid:65536", "temporal.example.invalid:abc"):
            with self.subTest(address=address), self.assertRaises(ValueError):
                runtime.settings(dict(self.env, TEMPORAL_ADDRESS=address))

    def test_secret_not_returned(self):
        config = runtime.settings(self.env)
        self.assertNotIn("AIOPS_INTERNAL_TOKEN", config)
        self.assertEqual(config["environment"], "PRODUCTION")

    def session(self, workflow="local", activity="local"):
        client = AsyncMock()
        client.namespace = "default"
        client.identity = "local"
        client.service_client.check_health.return_value = True

        async def describe(request):
            kind = runtime.TaskQueueType.TASK_QUEUE_TYPE_WORKFLOW
            identity = workflow if request.task_queue_type == kind else activity
            rows = [] if not identity else [SimpleNamespace(identity=identity)]
            return SimpleNamespace(pollers=rows)

        client.workflow_service.describe_task_queue.side_effect = describe
        return runtime.ReadinessSession(client, SimpleNamespace(is_running=True),
                                        runtime.settings(self.env))

    async def check_unavailable(self, session):
        with patch.object(runtime, "_session", session), patch.dict(runtime.os.environ, self.env):
            with self.assertRaises(HTTPException) as ctx:
                await runtime.health()
        self.assertEqual(ctx.exception.status_code, 503)

    async def test_unavailable_temporal_fails_closed(self):
        session = self.session()
        session.client.service_client.check_health.side_effect = OSError("offline")
        await self.check_unavailable(session)

    async def test_missing_or_foreign_poller_is_unhealthy(self):
        for workflow, activity in ((None, "local"), ("other", "local"),
                                   ("local", None), ("local", "other")):
            with self.subTest(workflow=workflow, activity=activity):
                await self.check_unavailable(self.session(workflow, activity))

    async def test_stopped_or_replaced_worker_cannot_reuse_stale_pollers(self):
        await self.check_unavailable(None)
        session = self.session()
        session.worker.is_running = False
        await self.check_unavailable(session)
        session.worker.is_running = True

        async def replace_session():
            runtime._session = self.session()
            return True

        session.client.service_client.check_health.side_effect = replace_session
        await self.check_unavailable(session)

    async def test_connected_temporal_does_not_authorize_execution(self):
        with patch.object(runtime, "_session", self.session()), patch.dict(runtime.os.environ, self.env):
            result = await runtime.health()
        self.assertFalse(result["execution_enabled"])
        self.assertTrue(result["workflows_registered"])
        self.assertEqual((result["workflow_pollers"], result["activity_pollers"]), (1, 1))
        self.assertTrue(result["temporal_connected"])


if __name__ == "__main__":
    unittest.main()
