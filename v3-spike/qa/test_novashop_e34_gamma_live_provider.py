"""Focused provider tests: the live owner must be reread on every request."""
import os
import unittest
from unittest.mock import patch
from novashop_e34_gamma_live_provider import live_readback
from novashop_s3_evidence import EvidencePublisher


RUN = "RUN-0123456789ABCDEF"


class LiveProviderTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted",
            "GITHUB_REPOSITORY": "alimtalbi-ata/aiops"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.snapshot = {"run": {"run_id": RUN}, "evidence": []}
        self.report = {"classification": "E34_INDEPENDENT_SAMPLE_LAB",
                       "result": "PASS", "production_authorized": False,
                       "operational_decision": "DENY", "action_owner": "LAB_TEST_CLEANUP",
                       "source_sha": "a" * 40, "snapshot": self.snapshot}
        self.owner = object.__new__(EvidencePublisher)
        self.read = patch.object(EvidencePublisher, "read_exact", return_value=self.snapshot)
        self.mock_read = self.read.start()
        self.addCleanup(self.read.stop)

    def test_each_request_rereads_core_and_evidence(self):
        callback = live_readback(self.owner, self.report)
        self.assertEqual(callback(RUN), self.report)
        self.assertEqual(callback(RUN), self.report)
        self.assertEqual(self.mock_read.call_count, 3)

    def test_wrong_run_denied(self):
        callback = live_readback(self.owner, self.report)
        with self.assertRaises(Exception):
            callback("RUN-FFFFFFFFFFFFFFFF")

    def test_changed_live_snapshot_denied(self):
        callback = live_readback(self.owner, self.report)
        self.mock_read.return_value = {"run": {"run_id": RUN}, "evidence": [{"changed": True}]}
        with self.assertRaises(Exception):
            callback(RUN)

    def test_unqualified_report_denied(self):
        self.report["result"] = "INCOMPLETE"
        with self.assertRaises(Exception):
            live_readback(self.owner, self.report)


if __name__ == "__main__":
    unittest.main()
