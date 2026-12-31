import unittest
from signed_context_envelope import EnvelopeRejected, sign_payload, verify_context_envelope


class EnvelopeTest(unittest.TestCase):
    def setUp(self):
        self.key = b"K" * 32
        self.payload = {
            "issuer": "gamma-lab", "tenant_id": "tenant-a", "actor_id": "actor-7",
            "run_id": "RUN-CI-0000000000000001",
            "incident_id": "INC-CI-00000000000000000000000000000001",
            "issued_at": 1000, "expires_at": 1100, "nonce": "A" * 24,
            "evidence_refs": [{"evidence_id": "E-1", "sha256": "a" * 64}],
        }
        self.store = {"E-1": {"sha256": "a" * 64, "tenant_id": "tenant-a", "run_id": "RUN-CI-0000000000000001",
                               "incident_id": "INC-CI-00000000000000000000000000000001", "verified": True}}
        self.nonces = set()

    def envelope(self, payload=None):
        p = payload if payload is not None else self.payload
        return {"key_id": "gamma-lab", "payload": p, "signature": sign_payload(p, self.key)}

    def verify(self, envelope=None, **changes):
        args = dict(trusted_keys={"gamma-lab": self.key}, expected_tenant="tenant-a",
                    expected_actor="actor-7", now=1050, consumed_nonces=self.nonces,
                    evidence_lookup=self.store.get)
        args.update(changes)
        return verify_context_envelope(envelope or self.envelope(), **args)

    def test_accepts_and_consumes_nonce(self):
        result = self.verify()
        self.assertTrue(result["verified"])
        self.assertFalse(result["production_authorized"])
        with self.assertRaises(EnvelopeRejected):
            self.verify()

    def test_rejects_tamper_unknown_key_and_wrong_actor_tenant(self):
        changed = dict(self.payload, actor_id="attacker")
        with self.assertRaises(EnvelopeRejected):
            self.verify(self.envelope(changed))
        with self.assertRaises(EnvelopeRejected):
            self.verify(trusted_keys={})
        with self.assertRaises(EnvelopeRejected):
            self.verify(expected_actor="attacker")
        with self.assertRaises(EnvelopeRejected):
            self.verify(expected_tenant="tenant-b")

    def test_rejects_time_and_identifier_errors(self):
        for changes in ({"expires_at": 1049}, {"expires_at": 1050}, {"issued_at": 1081}, {"expires_at": 1400},
                        {"run_id": "bad"}, {"incident_id": []}):
            with self.subTest(changes=changes), self.assertRaises(EnvelopeRejected):
                self.verify(self.envelope(dict(self.payload, **changes)))

    def test_rejects_bad_evidence(self):
        self.store["E-1"]["tenant_id"] = "tenant-b"
        with self.assertRaises(EnvelopeRejected):
            self.verify()
        self.store["E-1"]["tenant_id"] = "tenant-a"
        self.store["E-1"]["verified"] = False
        with self.assertRaises(EnvelopeRejected):
            self.verify()
        self.store.clear()
        with self.assertRaises(EnvelopeRejected):
            self.verify()

    def test_rejects_evidence_for_another_run_or_incident(self):
        self.store["E-1"]["run_id"] = "RUN-CI-0000000000000002"
        with self.assertRaises(EnvelopeRejected):
            self.verify()
        self.store["E-1"]["run_id"] = self.payload["run_id"]
        self.store["E-1"]["incident_id"] = "INC-CI-00000000000000000000000000000002"
        with self.assertRaises(EnvelopeRejected):
            self.verify()

    def test_rejects_duplicate_or_malformed_refs(self):
        ref = self.payload["evidence_refs"][0]
        with self.assertRaises(EnvelopeRejected):
            self.verify(self.envelope(dict(self.payload, evidence_refs=[ref, ref])))
        with self.assertRaises(EnvelopeRejected):
            self.verify(self.envelope(dict(self.payload, evidence_refs=[{"evidence_id": "E-1", "sha256": "bad"}])))

    def test_rejects_schema_and_issuer_mismatch(self):
        with self.assertRaises(EnvelopeRejected):
            self.verify({"key_id": "gamma-lab", "payload": self.payload,
                         "signature": "0" * 64, "extra": 1})
        with self.assertRaises(EnvelopeRejected):
            self.verify(self.envelope(dict(self.payload, issuer="other")))


if __name__ == "__main__":
    unittest.main()
