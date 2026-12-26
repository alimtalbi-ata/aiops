"""Synthetic normalized DTO fixtures, not native webhook or live provider tests."""
import unittest
from keep_adapter import normalize_with_evidence, verify_evidence
from event_store import VALIDATOR

class ProviderFixtures(unittest.TestCase):
    def test_monitoring_sources(self):
        for provider in ("prometheus", "grafana", "zabbix"):
            for status in ("firing", "resolved"):
                with self.subTest(provider=provider, status=status):
                    payload = dict(name="DiskPressure", severity="critical",
                                   status=status, fingerprint="source-alert-1",
                                   source=[provider])
                    envelope, raw = normalize_with_evidence(
                        payload, tenant="lab", instance=provider, ci="disk1",
                        domain="storage", delivery_id="delivery-"+status,
                        at="2026-12-23T12:00:00Z")
                    VALIDATOR.validate(envelope)
                    self.assertTrue(verify_evidence(envelope, raw))
                    self.assertEqual(envelope["instance"], provider)
                    self.assertNotEqual(envelope["event"], payload["fingerprint"])

if __name__ == "__main__":
    unittest.main()
