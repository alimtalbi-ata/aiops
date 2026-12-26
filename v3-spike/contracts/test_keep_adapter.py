import unittest
from keep_adapter import normalize, normalize_with_evidence, verify_evidence
from event_store import VALIDATOR

class KeepAdapterTests(unittest.TestCase):
    def setUp(self):
        self.payload = dict(name="disk", status="firing", severity="critical")
        self.scope = dict(tenant="t1", instance="keep1", ci="disk1", domain="storage",
                          delivery_id="delivery1", at="2026-12-23T12:00:00Z")

    def test_contract(self):
        result = normalize(self.payload, **self.scope)
        VALIDATOR.validate(result)
        self.assertEqual(result["mode"], "SYNTHETIC")
        self.assertEqual(result, normalize(dict(reversed(list(self.payload.items()))), **self.scope))

    def test_scope(self):
        result = normalize(dict(self.payload, tenant="untrusted"), **self.scope)
        self.assertEqual(result["tenant"], "t1")

    def test_resolution_changes_digest(self):
        self.assertNotEqual(normalize(self.payload, **self.scope)["digest"],
                            normalize(dict(self.payload, status="resolved"), **self.scope)["digest"])

    def test_evidence(self):
        envelope, raw = normalize_with_evidence(self.payload, **self.scope)
        self.assertTrue(verify_evidence(envelope, raw))
        self.assertFalse(verify_evidence(envelope, raw + b" "))
        self.assertFalse(verify_evidence(envelope, "not bytes"))
        self.assertEqual(envelope, normalize(self.payload, **self.scope))

    def test_invalid(self):
        for payload in (dict(self.payload, status="unknown"), dict(self.payload, severity="unknown")):
            with self.assertRaises(ValueError):
                normalize(payload, **self.scope)
        with self.assertRaises(ValueError):
            normalize(self.payload, **dict(self.scope, at="2026-02-30T12:00:00Z"))

if __name__ == "__main__":
    unittest.main()
