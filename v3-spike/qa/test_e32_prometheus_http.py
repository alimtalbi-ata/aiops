"""Only changed metrics HTTP contract; fake DB counts, real ASGI serialization and parser."""
import importlib
import unittest
from types import SimpleNamespace
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

class MetricsHTTP(unittest.TestCase):
    def test_exact_five_targets(self):
        cases=(
            ("core.main",(17,3,4,10),{"aiops_runs_total":17,"aiops_runs_running":3,"aiops_runs_blocked":4,"aiops_runs_resolved":10}),
            ("twin.main",(45,5,2),{"aiops_twin_nodes":45,"aiops_twin_degraded":5,"aiops_twin_failed":2}),
            ("evidence.main",(23,),{"aiops_evidence_total":23}),
            ("policy.main",None,{"aiops_policy_up":1}),
            ("worker.v3_boundary",None,{"aiops_worker_up":1}),
        )
        for name,row,want in cases:
            with self.subTest(service=name):
                mod=importlib.import_module(name)
                if row is not None:
                    with patch.object(mod,"db") as db:
                        c=MagicMock()
                        db.return_value.__enter__.return_value=c
                        c.execute.return_value.fetchone.return_value=row
                        response=TestClient(mod.app).get("/metrics")
                        c.execute.assert_called_once()
                elif name=="worker.v3_boundary":
                    # No Temporal server in this HTTP-only test: retain the real
                    # readiness guard and substitute only the SDK health result.
                    check=AsyncMock(return_value=True)
                    sdk=SimpleNamespace(service_client=SimpleNamespace(check_health=check))
                    with patch.object(mod,"client",None), patch.object(mod,"probe_verified",False):
                        self.assertEqual(TestClient(mod.app).get("/metrics").status_code,503)
                    with patch.object(mod,"client",sdk), patch.object(mod,"probe_verified",True):
                        response=TestClient(mod.app).get("/metrics")
                        check.assert_awaited_once()
                        check.return_value=False
                        self.assertEqual(TestClient(mod.app).get("/metrics").status_code,503)
                else:
                    response=TestClient(mod.app).get("/metrics")
                self.assertEqual(response.status_code,200)
                self.assertTrue(response.headers["content-type"].startswith("text/plain; version=0.0.4"))
                got={sample.name:sample.value for family in text_string_to_metric_families(response.text) for sample in family.samples}
                self.assertEqual(got,want)
                self.assertTrue(response.text.endswith("\n"))
