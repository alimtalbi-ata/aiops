import copy
import json
import sys
import unittest
import zipfile

from installed_n8n_evidence_admission import PINS, admit_installed_receipt


class InstalledReceiptTests(unittest.TestCase):
    def setUp(self):
        self.receipt = {
            "classification": "V3_FULL_ENTERPRISE_INSTALLED_N8N_INTAKE_ONLY",
            "workflow_id": "V3N8NWORKFLOW001", "result": "PASS",
            "family": "VCENTER_API_DOWN", "executions": 1, "execution_receipts": 0,
            "action_authorized": False, "runtime_qualified": False,
            "production_authorized": False, "source_sha": "a" * 40,
            "receiver_daemon": "11111111-2222-3333-4444-555555555555",
            "bom_sha256": "sha256:" + "b" * 64, "archive_sha256": "sha256:" + "c" * 64,
        }
        run = "RUN-1234567890ABCDEF"
        incident = "INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1"
        self.receipt["canonical"] = {
            "run_id": run, "incident_id": incident, "mode": "DEMO", "status": "CREATED",
            "tenant": "synthetic-demo", "synthetic": True,
            "scenario_id": "N8N-SYNTHETIC-INTAKE", "execution_receipts": 0,
            "nonpending_stages": 0, "gates": 0,
        }
        self.receipt["gateway_receipt"] = {
            "classification": "V3_N8N_SYNTHETIC_INTAKE_ONLY", "run_id": run,
            "incident_id": incident, "core_status": "CREATED", "execution_submitted": False,
            "action_authorized": False, "production_authorized": False,
        }
        self.live = {k: self.receipt[k] for k in PINS}
        self.calls = []
        self.core = {"run_id": run, "incident_id": incident, "family": self.receipt["family"],
                     "core_status": "CREATED", "evidence_ids": [], "operational_decision": "DENY",
                     "synthetic": True, "action_authorized": False, "execution_submitted": False,
                     "production_authorized": False}

    def read(self, run):
        self.calls.append(run)
        return self.core

    def go(self):
        return admit_installed_receipt(self.receipt, self.live, self.read)

    def test_exact_intake_reads_once(self):
        result = self.go()
        self.assertEqual(self.calls, [self.core["run_id"]])
        self.assertEqual(result, self.core)
        self.assertIsNot(result, self.core)

    def test_foreign_pins_never_read_core(self):
        for key in PINS:
            with self.subTest(key=key):
                original = self.live[key]
                self.live[key] = original[:-1] + ("0" if original[-1] != "0" else "1")
                with self.assertRaisesRegex(ValueError, "wrong receiver or candidate"):
                    self.go()
                self.live[key] = original
        self.assertEqual(self.calls, [])

    def test_bad_receipts_never_read_core(self):
        original = copy.deepcopy(self.receipt)
        for group, key, value in (
            ("canonical", "tenant", "foreign"), ("canonical", "gates", False),
            ("gateway_receipt", "run_id", "RUN-1234567890ABCDEE"),
            ("gateway_receipt", "execution_submitted", 0), (None, "executions", True),
        ):
            with self.subTest(group=group, key=key):
                self.receipt = copy.deepcopy(original)
                (self.receipt[group] if group else self.receipt)[key] = value
                with self.assertRaises(ValueError):
                    self.go()
        self.assertEqual(self.calls, [])

    def test_core_incident_mismatch_fails(self):
        self.core["incident_id"] = "INC-N8N-LAB-VCENTER_API_DOWN-DEMO1"
        with self.assertRaisesRegex(ValueError, "Core does not match"):
            self.go()

    def test_core_already_published_fails(self):
        self.core["evidence_ids"] = ["EVD-1234567890ABCDEF"]
        with self.assertRaisesRegex(ValueError, "Core does not match"):
            self.go()

    def test_unavailable_core_propagates_without_retry(self):
        def unavailable(run):
            self.calls.append(run)
            raise ConnectionError
        with self.assertRaises(ConnectionError):
            admit_installed_receipt(self.receipt, self.live, unavailable)
        self.assertEqual(self.calls, [self.core["run_id"]])


if __name__ == "__main__":
    unittest.main()
