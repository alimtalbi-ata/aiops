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

class LifecycleScopeTests(unittest.TestCase):
    def test_scope_isolation(self):
        from keep_replay import lifecycle_identity
        scope = dict(tenant="lab", instance="prometheus", ci="disk1", provider_fingerprint="abc123")
        expected = lifecycle_identity(**scope)
        self.assertEqual(expected, lifecycle_identity(**scope))
        for key in scope:
            with self.subTest(key=key):
                self.assertNotEqual(expected, lifecycle_identity(**dict(scope, **{key: "other"})))

    def test_invalid_fingerprint(self):
        from keep_replay import native_fingerprint
        for value in ("", "a b", "x"*257, 123):
            with self.subTest(value=value), self.assertRaises(ValueError):
                native_fingerprint("prometheus", {"fingerprint": value})

    def test_no_guessed_identity(self):
        from keep_replay import native_fingerprint
        self.assertIsNone(native_fingerprint("prometheus", {}))
        self.assertIsNone(native_fingerprint("zabbix", {"id": "123"}))
        with self.assertRaises(ValueError):
            native_fingerprint("grafana", {"alerts": []})

if __name__ == "__main__":
    unittest.main()
