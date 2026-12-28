import unittest

from copy import deepcopy

import test_e36_decision_projection as fixture

from ai_invocation_ledger import validate_record
from e36_decision_projection import validate_e36_projection
from enterprise_context import digest


class E36LedgerEdgeTests(unittest.TestCase):

    def setUp(self):
        self.fixture = fixture.E36DecisionTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def test_missing_record_digest_refused(self):
        record, _ = self.fixture.saved()

        del record["e36_projection_sha256"]

        with self.assertRaisesRegex(
            ValueError, "missing E36 record projection digest"
        ):
            validate_record(record)

    def test_legacy_record_accepted(self):
        record, decision = self.fixture.saved(False)

        validate_record(record)
        validate_e36_projection(decision, record)

    def test_no_invocation_projection(self):
        record, decision = self.fixture.saved()

        record["invocations"] = []
        record["state"] = "UNKNOWN"

        decision["state"] = "UNKNOWN"
        decision["analyst"] = None
        decision["critic"] = None
        decision["observed_evidence"] = []

        projection = decision["e36_evidence"]
        projection["candidates"] = []

        record["e36_projection_sha256"] = digest(
            projection
        )
        decision["receipt_sha256"] = digest(record)

        validate_record(record)
        validate_e36_projection(decision, record)

        self.assertEqual(
            decision["operational_decision"], "DENY"
        )

    def test_no_invocation_missing_projection_refused(self):
        record, decision = self.fixture.saved()

        record["invocations"] = []
        record["state"] = "UNKNOWN"

        decision["state"] = "UNKNOWN"
        decision["analyst"] = None
        decision["critic"] = None
        decision["observed_evidence"] = []

        del decision["e36_evidence"]

        with self.assertRaises(ValueError):
            validate_e36_projection(decision, record)

    def test_analyst_abstention_projection(self):
        record, decision = self.fixture.saved()

        record["invocations"] = record["invocations"][:1]
        record["state"] = "UNKNOWN"

        decision["state"] = "UNKNOWN"
        decision["critic"] = None
        decision["analyst"] = {
            "candidate_id": None,
            "verdict": "ABSTAIN",
            "evidence_ids": [],
            "reference_ids": []
        }

        decision["observed_evidence"] = []
        decision["e36_evidence"]["candidates"] = []

        record["e36_projection_sha256"] = digest(
            decision["e36_evidence"]
        )

        decision["receipt_sha256"] = digest(record)

        validate_record(record)
        validate_e36_projection(decision, record)

    def test_abstention_cannot_inject_candidate(self):
        record, decision = self.fixture.saved()

        record["invocations"] = record["invocations"][:1]
        record["state"] = "UNKNOWN"

        decision["state"] = "UNKNOWN"
        decision["critic"] = None
        decision["analyst"] = {
            "candidate_id": None,
            "verdict": "ABSTAIN",
            "evidence_ids": [],
            "reference_ids": []
        }

        # Even with matching hashes, a foreign candidate
        # must not survive structural validation.
        record["e36_projection_sha256"] = digest(
            decision["e36_evidence"]
        )

        with self.assertRaises(ValueError):
            validate_e36_projection(decision, record)


if __name__ == "__main__":
    unittest.main(verbosity=2)
