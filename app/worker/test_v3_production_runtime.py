"""Focused contract tests: production readiness never admits LAB actions."""
import unittest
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

    def test_deployment_identifier_matches_workflow_bounds(self):\n        for deployment_id in (" " , "x" * 129, " prod-example", "prod-example "):\n            with self.subTest(deployment_id=deployment_id), self.assertRaises(ValueError):\n                runtime.settings(dict(self.env, AIOPS_V3_DEPLOYMENT_ID=deployment_id))\n        self.assertEqual(runtime.settings(dict(self.env, AIOPS_V3_DEPLOYMENT_ID="x" * 128))["deployment_id"], "x" * 128)\n\n    def test_temporal_tls_required(self):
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
                        "temporal.example.invalid:65536", "temporal.example.invalid:abc",
                        "https://temporal.example.invalid:7233",
                        "user@temporal.example.invalid:7233",
                        "temporal.example.invalid:7233/path",
                        "temporal.example.invalid:7233?token=x",
                        "temporal.example.invalid:7233#fragment",
                        "temporal.example.invalid :7233",
                        "temporal.example.invalid\\\\share:7233",
                        "temporal.example.invalid:7233:7234",
                        "[temporal.example.invalid:7233",
                        "[]:7233", "[not-ipv6]:7233", "[::gg]:7233",
                        "temporal[bad].example.invalid:7233",
                        "bad_host.example.invalid:7233",
                        "-temporal.example.invalid:7233",
                        "temporal-.example.invalid:7233",
                        "temporal..example.invalid:7233",
                        "temporal!.example.invalid:7233",
                        ("a" * 64) + ".example.invalid:7233"):
            with self.subTest(address=address), self.assertRaises(ValueError):
                runtime.settings(dict(self.env, TEMPORAL_ADDRESS=address))

    def test_valid_dns_temporal_address(self):
        config = runtime.settings(self.env)
        self.assertEqual(config["temporal_address"], "temporal.example.invalid:7233")

    def test_valid_ipv6_temporal_address(self):
        config = runtime.settings(dict(self.env, TEMPORAL_ADDRESS="[2001:db8::1]:7233"))
        self.assertEqual(config["temporal_address"], "[2001:db8::1]:7233")

    def test_secret_not_returned(self):
        config = runtime.settings(self.env)
        self.assertNotIn("AIOPS_INTERNAL_TOKEN", config)
        self.assertEqual(config["environment"], "PRODUCTION")

    async def test_unavailable_temporal_fails_closed(self):
        with patch.object(runtime, "settings", return_value=runtime.settings(self.env)):
            with patch.object(runtime.Client, "connect", new=AsyncMock(side_effect=OSError("offline"))):
                with self.assertRaises(HTTPException) as ctx:
                    await runtime.health()
        self.assertEqual(ctx.exception.status_code, 503)

    async def test_temporal_connect_timeout_fails_closed(self):
        with patch.object(runtime, "settings", return_value=runtime.settings(self.env)):
            with patch.object(runtime.Client, "connect", new=AsyncMock(side_effect=TimeoutError)):
                with self.assertRaises(HTTPException) as ctx:
                    await runtime.health()
        self.assertEqual(ctx.exception.status_code, 503)

    async def test_temporal_queue_timeout_fails_closed(self):
        client = AsyncMock()
        client.namespace = "default"
        client.service_client.check_health.return_value = True
        client.workflow_service.describe_task_queue.side_effect = TimeoutError
        with patch.object(runtime, "settings", return_value=runtime.settings(self.env)):
            with patch.object(runtime.Client, "connect", new=AsyncMock(return_value=client)):
                with self.assertRaises(HTTPException) as ctx:
                    await runtime.health()
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertEqual(ctx.exception.detail, "Production readiness task queue unavailable")

    async def test_connected_temporal_without_poller_is_unhealthy(self):
        client = AsyncMock()
        client.namespace = "default"
        client.service_client.check_health.return_value = True
        client.workflow_service.describe_task_queue.return_value.pollers = []
        with patch.object(runtime, "settings", return_value=runtime.settings(self.env)):
            with patch.object(runtime.Client, "connect", new=AsyncMock(return_value=client)):
                with self.assertRaises(HTTPException) as ctx:
                    await runtime.health()
        self.assertEqual(ctx.exception.status_code, 503)

    async def test_workflow_without_activity_poller_is_unhealthy(self):
        client = AsyncMock()
        client.namespace = "default"
        client.service_client.check_health.return_value = True
        queues = {runtime.TaskQueueType.TASK_QUEUE_TYPE_WORKFLOW: [object()],
                  runtime.TaskQueueType.TASK_QUEUE_TYPE_ACTIVITY: []}

        def describe(request):
            from types import SimpleNamespace
            return SimpleNamespace(pollers=queues[request.task_queue_type])

        client.workflow_service.describe_task_queue.side_effect = describe
        with patch.object(runtime, "settings", return_value=runtime.settings(self.env)), \
                patch.object(runtime.Client, "connect", new=AsyncMock(return_value=client)):
            with self.assertRaises(HTTPException) as ctx:
                await runtime.health()
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertEqual(ctx.exception.detail, "Production readiness activity not polling")

    async def test_connected_temporal_does_not_authorize_execution(self):
        client = AsyncMock()
        client.service_client.check_health.return_value = True
        client.namespace = "default"
        client.workflow_service.describe_task_queue.return_value.pollers = [object()]
        with patch.object(runtime, "settings", return_value=runtime.settings(self.env)):
            with patch.object(runtime.Client, "connect", new=AsyncMock(return_value=client)):
                result = await runtime.health()
        self.assertFalse(result["execution_enabled"])
        self.assertTrue(result["workflows_registered"])
        self.assertEqual(result["workflow_pollers"], 1)
        self.assertEqual(result["activity_pollers"], 1)
        self.assertTrue(result["temporal_connected"])


if __name__ == "__main__":
    unittest.main()
