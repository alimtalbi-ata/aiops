"""Run against the original signed-runtime receipt, mutating only in-memory test copies."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from verify_payment_845 import ARCHIVE, KEYS, digest, read, verify


class Readback(unittest.TestCase):
    def setUp(self):
        self.docs = deepcopy(self.original)

    def test_receipt_and_abstention(self):
        verified = verify(self.docs)
        self.assertEqual(verified["observed_reduction_ms"], 110.251)
        self.assertEqual(verified["offline_without_evidence"],
                         dict(hypothesis="UNKNOWN", supported=False, decision="DENY"))

    def test_missing_citation(self):
        self.docs[0]["original_evidence"].pop()
        with self.assertRaisesRegex(ValueError, "evidence mismatch"):
            verify(self.docs)

    def test_cross_run_and_tenant(self):
        for table, field in (("runs", "tenant_id"), ("grants", "run_id"),
                             ("evidence", "payload_hash"), ("policy", "decision")):
            with self.subTest(field=field):
                docs = deepcopy(self.original)
                pg = docs[1]
                pg["snapshot"][table][0][field] = "foreign"
                pg["snapshot_sha256"] = digest(pg["snapshot"])
                with self.assertRaises(ValueError):
                    verify(docs)

    def test_foreign_worker(self):
        self.docs[2]["action_receipt_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "foreign Worker"):
            verify(self.docs)

    def test_no_recovery(self):
        self.docs[0]["measurements"]["recovery_ms"] = 120.953
        with self.assertRaisesRegex(ValueError, "recovery not supported"):
            verify(self.docs)

    def test_missing_refusal(self):
        self.docs[3]["without_grant_refused"] = False
        with self.assertRaisesRegex(ValueError, "scope"):
            verify(self.docs)


if __name__ == "__main__":
    Readback.original = read(Path(sys.argv.pop(1)), ARCHIVE, KEYS)
    unittest.main()
