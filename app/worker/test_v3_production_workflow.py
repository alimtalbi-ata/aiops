"""Focused production Temporal readiness registration contract."""
import inspect
import unittest
from unittest.mock import patch

from worker import v3_production_runtime as runtime
from worker import v3_production_workflow as production
from worker import v3_boundary_workflow as lab


class ProductionWorkflowTests(unittest.IsolatedAsyncioTestCase):
    def test_isolated_from_lab_workflows(self):
        self.assertIsNot(production.ProductionReadinessWorkflow, lab.V3ReadinessWorkflow)
        source = inspect.getsource(production)
        self.assertNotIn("v3_boundary_start", source)
        self.assertNotIn("v3_novashop_s3_restore", source)
        self.assertIn("maximum_attempts=1", source)

    async def test_probe_rejects_foreign_deployment(self):
        with patch.object(runtime, "settings", return_value={"deployment_id": "prod-a"}):
            with self.assertRaises(ValueError):
                await runtime.production_readiness_probe("prod-b")

    async def test_probe_is_read_only(self):
        with patch.object(runtime, "settings", return_value={"deployment_id": "prod-a"}):
            result = await runtime.production_readiness_probe("prod-a")
        self.assertEqual(result["remediation_attempts"], 0)
        self.assertEqual(result["classification"], "READ_ONLY")


if __name__ == "__main__":
    unittest.main()
