import base64
import hashlib
import unittest

from observed_admission import validate_observed_source, immutable_conflict


class ObservedAdmissionTests(unittest.TestCase):
    def setUp(self):
        raw = b'{"synthetic":true,"phase":"BASELINE"}'
        self.kw = dict(tenant_id="tenant-lab", run_id="RUN-1234567890ABCDEF",
                       external_id="storage-baseline",
                       source_base64=base64.b64encode(raw).decode(),
                       source_sha256=hashlib.sha256(raw).hexdigest(),
                       idempotency_key="a" * 64)

    def test_exact_source_and_replay(self):
        row = validate_observed_source(**self.kw)
        self.assertEqual(row["source_bytes"], base64.b64decode(self.kw["source_base64"]))
        self.assertFalse(immutable_conflict(row, dict(row)))
        self.assertTrue(immutable_conflict(row, {**row, "run_id": "RUN-FFFFFFFFFFFFFFFF"}))
        self.assertTrue(immutable_conflict(row, {**row, "source_sha256": "b" * 64}))

    def test_invalid_source_and_scope_rejected(self):
        cases = [
            ("tenant_id", "../foreign"), ("run_id", "RUN-bad"),
            ("source_sha256", "0" * 64), ("source_base64", "@@"),
            ("source_base64", base64.b64encode(b"x" * 65537).decode()),
            ("idempotency_key", "invalid"),
        ]
        for key, value in cases:
            with self.subTest(key=key, value=str(value)[:20]):
                with self.assertRaises(ValueError):
                    validate_observed_source(**{**self.kw, key: value})


if __name__ == "__main__":
    unittest.main()
