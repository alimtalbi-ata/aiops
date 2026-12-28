import unittest

from copy import deepcopy

import test_e36_ledger as fixture

from ai_invocation_ledger import InvocationLedger
from e36_decision_projection import validate_e36_projection
from e36_context_budget import canonical


class E36DecisionTests(unittest.TestCase):

    def setUp(self):
        self.fixture = fixture.E36LedgerTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def saved(self, enabled=True):
        result = self.fixture.execute(enabled=enabled)
        ident = result["review_id"]

        ledger = InvocationLedger(
            self.fixture.root.name
        )

        record = ledger.read(ident)["record"]
        decision = ledger.read_decision(ident)["decision"]

        return record, decision

    def test_persisted_availability(self):
        record, decision = self.saved()

        projection = decision["e36_evidence"]

        self.assertEqual(
            projection["version"], "E36_METADATA_V1"
        )

        self.assertEqual(
            projection["context_sha256"],
            record["context_sha256"]
        )

        self.assertEqual(
            len(projection["candidates"]), 1
        )

        rows = projection["candidates"][0]["availability"]

        self.assertEqual(len(rows), 2)
        self.assertTrue(all(
            r["status"] == "VERIFIED" for r in rows
        ))

        self.assertEqual(
            {r["evidence_id"] for r in rows},
            set(decision["analyst"]["evidence_ids"])
        )

    def test_legacy_readback(self):
        record, decision = self.saved(False)

        self.assertNotIn("e36_evidence", decision)
        validate_e36_projection(decision, record)

    def test_missing_projection_refused(self):
        record, decision = self.saved()

        del decision["e36_evidence"]

        with self.assertRaises(ValueError):
            validate_e36_projection(decision, record)

    def test_invalid_status_refused(self):
        record, decision = self.saved()

        decision["e36_evidence"]["candidates"][0][
            "availability"
        ][0]["status"] = "CAUSAL_PROOF"

        with self.assertRaises(ValueError):
            validate_e36_projection(decision, record)

    def test_foreign_evidence_refused(self):
        record, decision = self.saved()

        decision["e36_evidence"]["candidates"][0][
            "availability"
        ][0]["evidence_id"] = "EVD-" + "F" * 16

        with self.assertRaises(ValueError):
            validate_e36_projection(decision, record)

    def test_duplicate_evidence_refused(self):
        record, decision = self.saved()

        rows = decision["e36_evidence"]["candidates"][0][
            "availability"
        ]

        rows.append(deepcopy(rows[0]))

        with self.assertRaises(ValueError):
            validate_e36_projection(decision, record)

    def test_missing_evidence_refused(self):
        record, decision = self.saved()

        decision["e36_evidence"]["candidates"][0][
            "availability"
        ].pop()

        with self.assertRaises(ValueError):
            validate_e36_projection(decision, record)

    def test_foreign_candidate_refused(self):
        record, decision = self.saved()

        decision["e36_evidence"]["candidates"][0][
            "candidate_id"
        ] = "HC-FOREIGN"

        with self.assertRaises(ValueError):
            validate_e36_projection(decision, record)

    def test_context_substitution_refused(self):
        record, decision = self.saved()

        decision["e36_evidence"][
            "context_sha256"
        ] = "0" * 64

        with self.assertRaises(ValueError):
            validate_e36_projection(decision, record)

    def test_raw_payload_refused(self):
        record, decision = self.saved()

        decision["e36_evidence"]["payload"] = {
            "message": "unexpected raw content"
        }

        with self.assertRaises(ValueError):
            validate_e36_projection(decision, record)

    def test_no_operational_authority(self):
        record, decision = self.saved()

        self.assertIs(decision["action_authorized"], False)
        self.assertIs(decision["production_authorized"], False)
        self.assertEqual(decision["operational_decision"], "DENY")

        raw = canonical(decision["e36_evidence"])

        self.assertNotIn(b'"payload":', raw)
        self.assertNotIn(b'"excerpt":', raw)

    def test_legacy_projection_injection_refused(self):
        _, enriched = self.saved()
        record, legacy = self.saved(False)

        legacy["e36_evidence"] = deepcopy(
            enriched["e36_evidence"]
        )

        legacy["e36_evidence"]["context_sha256"] = (
            record["context_sha256"]
        )

        with self.assertRaises(ValueError):
            validate_e36_projection(legacy, record)


if __name__ == "__main__":
    unittest.main(verbosity=2)
