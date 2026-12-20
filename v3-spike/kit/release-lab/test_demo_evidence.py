import unittest
import hashlib
import json
from demo_evidence import build_observation, verify_readback


class EvidenceTests(unittest.TestCase):
    def test_readback(self):
        expected = build_observation("storage", "RUN-0123456789ABCDEF", "latency_ms", 40, "baseline")
        digest = hashlib.sha256(json.dumps(expected["payload"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        receipt = {"evidence_id": "EVD-123", "payload_hash": digest}
        item = {**expected, **receipt}
        self.assertTrue(verify_readback(expected, receipt, item)["readback_matches"])
        for bad in ({"payload_hash": "wrong"}, {"provenance": {}}, {"source": "foreign"}):
            with self.assertRaises(ValueError):
                verify_readback(expected, receipt, {**item, **bad})

    def test_invalid_values(self):
        for value in (True, -1, float("nan"), float("inf"), 100001):
            with self.assertRaises(ValueError):
                build_observation("novashop", "RUN-0123456789ABCDEF", "latency_ms", value, "incident")

    def test_run_identity_in_payload(self):
        a = build_observation("storage", "RUN-0123456789ABCDEF", "latency_ms", 40, "baseline")
        b = build_observation("storage", "RUN-1123456789ABCDEF", "latency_ms", 40, "baseline")
        self.assertNotEqual(a["payload"], b["payload"])
