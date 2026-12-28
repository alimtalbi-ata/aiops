import unittest

from copy import deepcopy

from enterprise_context import digest
from e36_context_budget import canonical
from e36_technical_observations import extract


class E36TechnicalObservationTests(unittest.TestCase):

    def setUp(self):
        self.reference = {
            "run_id": "RUN-" + "A" * 16,
            "evidence_id": "EVD-" + "B" * 16,
            "incident_id": "INC-CI-INGEST-" + "c" * 32,
            "source": "metric:latency"
        }

        self.payload = {
            "run_id": self.reference["run_id"],
            "incident_id": self.reference["incident_id"],
            "signal": {
                "source": self.reference["source"],
                "observation": {
                    "metric": "latency_ms",
                    "phase": "incident",
                    "value": 850.5
                },
                "enterprise": {
                    "message": "UNTRUSTED_FREE_TEXT"
                }
            }
        }

    def build(self):
        self.reference["payload_hash"] = digest(self.payload)
        self.reference["signal_sha256"] = digest(
            self.payload["signal"]
        )

        return {
            "classification": "SYNTHETIC_E36_CONTEXT",
            "status": "VERIFIED",
            "integrity_verified": True,
            "production_authorized": False,
            "operational_decision": "DENY",
            "run_id": self.reference["run_id"],
            "evidence_id": self.reference["evidence_id"],
            "payload_hash": self.reference["payload_hash"],
            "total_bytes": len(canonical(self.payload)),
            "payload": deepcopy(self.payload)
        }

    def test_latency_extraction(self):
        result = extract(self.build(), self.reference)
        self.assertEqual(result["value"], 850.5)
        self.assertEqual(result["unit"], "ms")
        self.assertFalse(result["causality_established"])

    def test_free_text_not_exported(self):
        result = extract(self.build(), self.reference)
        self.assertNotIn("UNTRUSTED_FREE_TEXT", str(result))
        self.assertNotIn("enterprise", result)

    def test_unverified_refused(self):
        item = self.build()
        item["integrity_verified"] = False
        with self.assertRaises(ValueError):
            extract(item, self.reference)

    def test_payload_tampering_refused(self):
        item = self.build()
        item["payload"]["signal"]["observation"]["value"] = 1
        with self.assertRaises(ValueError):
            extract(item, self.reference)

    def test_signal_hash_mismatch(self):
        item = self.build()
        self.reference["signal_sha256"] = "f" * 64
        with self.assertRaises(ValueError):
            extract(item, self.reference)

    def test_foreign_run_refused(self):
        item = self.build()
        self.reference["run_id"] = "RUN-" + "F" * 16
        with self.assertRaises(ValueError):
            extract(item, self.reference)

    def test_foreign_incident_refused(self):
        item = self.build()
        self.reference["incident_id"] = "FOREIGN"
        with self.assertRaises(ValueError):
            extract(item, self.reference)

    def test_source_mismatch_refused(self):
        item = self.build()
        self.reference["source"] = "metric:other"
        with self.assertRaises(ValueError):
            extract(item, self.reference)

    def test_unknown_metric_ignored(self):
        self.payload["signal"]["observation"]["metric"] = "cpu"
        self.assertIsNone(extract(self.build(), self.reference))

    def test_unknown_phase_ignored(self):
        self.payload["signal"]["observation"]["phase"] = "unknown"
        self.assertIsNone(extract(self.build(), self.reference))

    def test_invalid_values_refused(self):
        for value in (-1, True, "850", None, 86400001):
            with self.subTest(value=value):
                self.payload["signal"]["observation"]["value"] = value
                with self.assertRaises(ValueError):
                    extract(self.build(), self.reference)

    def test_extra_observation_field_refused(self):
        self.payload["signal"]["observation"]["command"] = "untrusted"
        with self.assertRaises(ValueError):
            extract(self.build(), self.reference)

    def test_production_authority_refused(self):
        item = self.build()
        item["production_authorized"] = True
        with self.assertRaises(ValueError):
            extract(item, self.reference)

    def test_input_unchanged(self):
        item = self.build()
        original = deepcopy(item)
        extract(item, self.reference)
        self.assertEqual(item, original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
