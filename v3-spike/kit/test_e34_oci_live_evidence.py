"""Focused contract tests for the packaged E34 Core/Evidence readback."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

RUN = "RUN-0123456789ABCDEF"
INC = "INC-CI-INGEST-" + "a" * 32
ROLES = ("BASELINE", "FAULT", "REFRESH")


def module():
    core = types.ModuleType("core_read")
    core.read_run = lambda *a, **k: None
    transport = types.ModuleType("bounded_http_transport")
    transport.get_ingestion_evidence = lambda *a, **k: None
    spec = importlib.util.spec_from_file_location("e34_oci_test", Path(__file__).with_name("e34_oci_live_evidence.py"))
    instance = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"core_read": core, "bounded_http_transport": transport}):
        spec.loader.exec_module(instance)
    return instance


def sample():
    return {"items": [
        {"evidence_id": "EVD-" + format(i + 1, "016X"),
         "source": "novashop-s3-live-preaction",
         "provenance": {"synthetic": True, "run_id": RUN},
         "payload": {"run_id": RUN, "incident_id": INC, "observation_role": role}}
        for i, role in enumerate(ROLES)]}


class E34OCIReadbackTest(unittest.TestCase):
    def setUp(self):
        self.m = module()
        self.core = patch.object(self.m, "read_run", return_value={
            "run": {"run_id": RUN, "incident_id": INC},
            "policy": "DENY", "production_authorized": False}).start()
        self.rows = patch.object(self.m, "get_ingestion_evidence", return_value=sample()).start()
        self.addCleanup(patch.stopall)

    def test_exact_live_readback_is_not_full_e34_pass(self):
        result = self.m.read_live(RUN, "a" * 64)
        self.assertEqual(set(result["evidence_ids"]), set(ROLES))
        self.assertFalse(result["e34_full_report_verified"])
        self.assertFalse(result["worker_temporal_verified"])
        self.assertFalse(result["production_authorized"])
        self.core.assert_called_once_with(18110, "a" * 64, RUN, include_ingestion_scenario=True)
        self.rows.assert_called_once_with(18112, RUN)

    def test_foreign_run_rejected_before_io(self):
        with self.assertRaises(ValueError):
            self.m.read_live("RUN-FOREIGN", "a" * 64)
        self.core.assert_not_called()

    def test_foreign_and_duplicate_evidence_rejected(self):
        for mutate in (
            lambda rows: rows[0]["payload"].update(run_id="RUN-FFFFFFFFFFFFFFFF"),
            lambda rows: rows[1].update(evidence_id=rows[0]["evidence_id"]),
            lambda rows: rows[2].update(source="foreign"),
            lambda rows: rows[1]["payload"].update(observation_role="BASELINE"),
        ):
            with self.subTest(mutate=mutate):
                rows = sample()
                mutate(rows["items"])
                self.rows.return_value = rows
                with self.assertRaises(ValueError):
                    self.m.read_live(RUN, "a" * 64)

    def test_missing_role_rejected(self):
        rows = sample()
        rows["items"].pop()
        self.rows.return_value = rows
        with self.assertRaises(ValueError):
            self.m.read_live(RUN, "a" * 64)

    def test_foreign_incident_rejected(self):
        rows = sample()
        rows["items"][0]["payload"]["incident_id"] = "INC-FOREIGN"
        self.rows.return_value = rows
        with self.assertRaises(ValueError):
            self.m.read_live(RUN, "a" * 64)

    def test_core_deny_required(self):
        self.core.return_value["production_authorized"] = True
        with self.assertRaises(ValueError):
            self.m.read_live(RUN, "a" * 64)


if __name__ == "__main__":
    unittest.main()
