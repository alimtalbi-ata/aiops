"""Native Alertmanager fixture with explicit expected normalized DTO.
Does not execute the upstream Keep runtime.
"""
import unittest
from keep_adapter import normalize_with_evidence, verify_evidence
from event_store import VALIDATOR

class NativePrometheusFixture(unittest.TestCase):
    def test_native_batch_expected_contract(self):
        batch = {"alerts": [
            {"status": "firing", "labels": {"alertname": "DiskPressure", "severity": "error"},
             "annotations": {"summary": "Synthetic disk alert"}, "fingerprint": "abc123"},
            {"status": "resolved", "labels": {"alertname": "DiskPressure", "severity": "error"},
             "annotations": {"summary": "Synthetic disk alert"}, "fingerprint": "abc123"}
        ]}
        for index, alert in enumerate(batch["alerts"]):
            # Expected output subset of the pinned Keep provider, not a replacement formatter.
            dto = dict(name=alert["labels"]["alertname"], status=alert["status"],
                       severity="high", source=["prometheus"], fingerprint=alert["fingerprint"])
            envelope, raw = normalize_with_evidence(dto, tenant="lab", instance="prometheus",
                ci="disk1", domain="storage", delivery_id=f"delivery-{index}",
                at="2026-12-23T12:00:00Z")
            VALIDATOR.validate(envelope)
            self.assertTrue(verify_evidence(envelope, raw))
            self.assertNotEqual(envelope["event"], alert["fingerprint"])

if __name__ == "__main__":
    unittest.main()
