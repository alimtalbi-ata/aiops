import unittest

from copy import deepcopy

from ingestion_demo import ingest
from enterprise_context import digest
from e36_context_budget import canonical
from e36_technical_observations import extract_native


class E36NativeObservationTests(unittest.TestCase):

    def setUp(self):
        self.resource = "NODE-CI-ENT-ASSET-PAR"
        self.timestamp = "2026-12-28T12:00:00Z"

        self.raw = {
            "id": "e36-native-metric",
            "kind": "metric",
            "source": "latency",
            "resource": self.resource,
            "tenant": "synthetic-demo",
            "synthetic": True,
            "severity": "warning",
            "observation": {
                "metric": "latency_ms",
                "phase": "incident",
                "value": 850.5
            },
            "enterprise": {
                "occurred_at": self.timestamp,
                "asset_id": self.resource,
                "application_id": "NODE-CI-ENT-APP-PAY",
                "measurement": {
                    "classification": "MEASURED_SYNTHETIC_LAB",
                    "method": "HTTP_MONOTONIC_MEDIAN_5",
                    "samples_ms": [
                        840, 850, 850.5, 860, 900
                    ]
                }
            }
        }

        signal = ingest([self.raw])[
            "incidents"
        ][0]["evidence"][0]

        self.reference = {
            "run_id": "RUN-" + "A" * 16,
            "evidence_id": "EVD-" + "B" * 16,
            "incident_id": "INC-CI-INGEST-" + "a" * 32,
            "event_id": signal["event_id"],
            "signal_sha256": signal["sha256"],
            "source": signal["source"],
            "occurred_at": self.timestamp
        }

        self.payload = {
            "run_id": self.reference["run_id"],
            "incident_id": self.reference["incident_id"],
            "resource": self.resource,
            "signal": signal
        }

    def build(self):
        sha = digest(self.payload)
        self.reference["payload_hash"] = sha

        return {
            "classification": "SYNTHETIC_E36_CONTEXT",
            "status": "VERIFIED",
            "integrity_verified": True,
            "production_authorized": False,
            "operational_decision": "DENY",
            "run_id": self.reference["run_id"],
            "evidence_id": self.reference["evidence_id"],
            "payload_hash": sha,
            "total_bytes": len(canonical(self.payload)),
            "payload": deepcopy(self.payload)
        }

    def extract(self):
        return extract_native(
            self.build(),
            self.reference,
            resource=self.resource
        )

    def test_native_ingestion_measurement(self):
        result = self.extract()
        self.assertEqual(result["value"], 850.5)
        self.assertTrue(result["measurement_verified"])
        self.assertFalse(result["causality_established"])

    def test_original_signal_hash_preserved(self):
        self.assertEqual(
            self.payload["signal"]["sha256"],
            self.reference["signal_sha256"]
        )
        self.assertIsNotNone(self.extract())

    def test_signal_tampering_with_rehashed_payload(self):
        self.payload["signal"]["observation"]["value"] = 1

        with self.assertRaises(ValueError):
            self.extract()

    def test_forged_signal_hash_refused(self):
        self.payload["signal"]["sha256"] = "f" * 64
        self.reference["signal_sha256"] = "f" * 64

        with self.assertRaises(ValueError):
            self.extract()

    def test_foreign_resource_refused(self):
        self.payload["resource"] = "NODE-CI-ENT-ASSET-LYO"

        with self.assertRaises(ValueError):
            self.extract()

    def test_foreign_event_refused(self):
        self.reference["event_id"] = "foreign-event"

        with self.assertRaises(ValueError):
            self.extract()

    def test_foreign_timestamp_refused(self):
        self.reference["occurred_at"] = (
            "2026-12-28T13:00:00Z"
        )

        with self.assertRaises(ValueError):
            self.extract()

    def test_native_resource_required(self):
        item = self.build()

        with self.assertRaises(ValueError):
            extract_native(
                item, self.reference, resource=None
            )

    def test_no_raw_signal_exported(self):
        result = self.extract()

        for key in ("signal", "enterprise", "samples_ms"):
            self.assertNotIn(key, result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
