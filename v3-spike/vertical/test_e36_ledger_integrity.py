import json
import unittest

from contextlib import closing
from copy import deepcopy

import test_e36_decision_projection as fixture

from ai_invocation_ledger import (
    InvocationLedger,
    validate_record
)
from e36_decision_projection import validate_e36_projection
from enterprise_context import digest


class E36LedgerIntegrityTests(unittest.TestCase):

    def setUp(self):
        self.fixture = fixture.E36DecisionTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def saved(self, enabled=True):
        return self.fixture.saved(enabled)

    def test_projection_digest_persisted(self):
        record, decision = self.saved()

        self.assertEqual(
            record["e36_projection_sha256"],
            digest(decision["e36_evidence"])
        )

        self.assertEqual(
            decision["receipt_sha256"],
            digest(record)
        )

    def test_valid_status_substitution_refused(self):
        record, decision = self.saved()

        for status in ("OMITTED", "NOT_RETRIEVED"):
            changed = deepcopy(decision)

            changed["e36_evidence"]["candidates"][0][
                "availability"
            ][0]["status"] = status

            with self.assertRaisesRegex(
                ValueError, "projection digest mismatch"
            ):
                validate_e36_projection(changed, record)

    def test_binding_digest_substitution_refused(self):
        record, decision = self.saved()

        decision["e36_evidence"]["binding_sha256"] = (
            "f" * 64
        )

        with self.assertRaises(ValueError):
            validate_e36_projection(decision, record)

    def test_missing_digest_refused(self):
        record, decision = self.saved()

        del record["e36_projection_sha256"]

        with self.assertRaises(ValueError):
            validate_e36_projection(decision, record)

    def test_malformed_digest_refused(self):
        record, _ = self.saved()

        record["e36_projection_sha256"] = "invalid"

        with self.assertRaises(ValueError):
            validate_record(record)

    def test_legacy_record_unchanged(self):
        record, decision = self.saved(False)

        self.assertNotIn(
            "e36_projection_sha256", record
        )

        self.assertNotIn("e36_evidence", decision)

        validate_record(record)
        validate_e36_projection(decision, record)

    def test_legacy_digest_injection_refused(self):
        record, _ = self.saved(False)

        record["e36_projection_sha256"] = "a" * 64

        with self.assertRaises(ValueError):
            validate_record(record)

    def test_sqlite_rehashed_tampering_refused(self):
        record, decision = self.saved()

        ledger = InvocationLedger(
            self.fixture.fixture.root.name
        )

        decision["e36_evidence"]["candidates"][0][
            "availability"
        ][0]["status"] = "OMITTED"

        # Simulate modification with recomputed decision hash,
        # without modifying the independent invocation receipt.
        with closing(ledger.clock.connect()) as db, db:
            db.execute(
                """UPDATE ai_decision_handoffs
                   SET payload=?, payload_hash=?
                   WHERE review_id=?""",
                (
                    json.dumps(decision),
                    digest(decision),
                    record["review_id"]
                )
            )

        with self.assertRaisesRegex(
            ValueError, "projection digest mismatch"
        ):
            ledger.read_decision(record["review_id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
