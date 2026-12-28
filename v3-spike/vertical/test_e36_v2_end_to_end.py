import unittest

from copy import deepcopy
from unittest.mock import patch

import test_e36_model_integration as model_fixture
import test_e36_ledger as ledger_fixture
import test_rag_model_advisory as rag_fixture

from rag_model_advisory import review_with_rag
from ai_invocation_ledger import InvocationLedger
from enterprise_context import digest
from e36_context_budget import canonical


class E36V2EndToEndTests(unittest.TestCase):

    def setUp(self):
        self.fixture = model_fixture.E36ModelIntegrationTests()
        self.fixture.setUp()

    def review(self, *, items=None, critic=None, analyst=None):
        captured = []

        with rag_fixture.provider(
            "fixture-a", "ANALYST", analyst
        ) as (a, ar), rag_fixture.provider(
            "fixture-c", "CRITIC", critic
        ) as (c, cr):

            result = review_with_rag(
                self.fixture.history,
                self.fixture.clock,
                a, c,
                e36_retrieved=(
                    self.fixture.items
                    if items is None else items
                ),
                e36_technical=True,
                context_sink=captured.append
            )

        return result, ar, cr, captured

    def test_both_models_receive_v2(self):
        result, ar, cr, captured = self.review()

        self.assertEqual(len(ar), 1)
        self.assertEqual(len(cr), 1)

        for payload in (ar[0], cr[0], captured[0]):
            self.assertEqual(
                payload["e36_projection_version"],
                "E36_TECHNICAL_V2"
            )

            for candidate in payload["candidates"]:
                self.assertIn(
                    "e36_technical_observations",
                    candidate
                )

        self.assertEqual(
            result["state"], "CANDIDATE_ONLY"
        )

    def test_v2_receipts(self):
        result, _, _, _ = self.review()

        self.assertEqual(
            [r["prompt_version"]
             for r in result["invocations"]],
            ["E36_V2", "E36_V2"]
        )

    def test_context_digest(self):
        result, _, _, captured = self.review()

        self.assertEqual(
            result["context_sha256"],
            digest(captured[0])
        )

    def test_independent_critic(self):
        result, _, cr, _ = self.review(
            critic=lambda o: o.update(
                verdict="CHALLENGE_CANDIDATE"
            )
        )

        self.assertEqual(result["state"], "DISPUTED")
        self.assertNotIn(
            "verdict", cr[0]["analyst_selection"]
        )

    def test_missing_evidence(self):
        _, ar, cr, _ = self.review(items=[])

        for payload in (ar[0], cr[0]):
            for candidate in payload["candidates"]:
                self.assertEqual(
                    candidate["e36_technical_observations"],
                    []
                )

                self.assertTrue(all(
                    r["status"] == "NOT_RETRIEVED"
                    for r in candidate[
                        "e36_evidence_availability"
                    ]
                ))

    def test_no_raw_payload(self):
        result, ar, cr, captured = self.review()

        for payload in (
            result, ar[0], cr[0], captured[0]
        ):
            raw = canonical(payload)

            for forbidden in (
                b'"payload":',
                b'"samples_ms":',
                b'"message":'
            ):
                self.assertNotIn(forbidden, raw)

    def test_operational_authority_denied(self):
        result, _, _, _ = self.review()

        self.assertEqual(
            result["operational_decision"], "DENY"
        )
        self.assertEqual(result["root_cause"], "UNKNOWN")
        self.assertIs(result["production_authorized"], False)
        self.assertIs(result["causality_established"], False)

    def test_corruption_stops_models(self):
        items = deepcopy(self.fixture.items)
        items[0]["payload"]["message"] = "modified"

        with rag_fixture.provider(
            "fixture-a", "ANALYST"
        ) as (a, ar), rag_fixture.provider(
            "fixture-c", "CRITIC"
        ) as (c, cr):

            with self.assertRaises(ValueError):
                review_with_rag(
                    self.fixture.history,
                    self.fixture.clock,
                    a, c,
                    e36_retrieved=items,
                    e36_technical=True
                )

            self.assertEqual(ar, [])
            self.assertEqual(cr, [])

    def test_analyst_abstention(self):
        result, ar, cr, _ = self.review(
            analyst=lambda o: o.update(
                candidate_id=None,
                evidence_ids=[],
                reference_reviews={},
                verdict="ABSTAIN"
            )
        )

        self.assertEqual(len(ar), 1)
        self.assertEqual(cr, [])
        self.assertEqual(result["state"], "UNKNOWN")

    def test_sqlite_v2_readback(self):
        fixture = ledger_fixture.E36LedgerTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)

        original = InvocationLedger.execute_rag

        def execute_v2(ledger, *args, **kwargs):
            kwargs["e36_technical"] = True
            return original(ledger, *args, **kwargs)

        with patch.object(
            InvocationLedger,
            "execute_rag",
            execute_v2
        ):
            fixture.execute(enabled=True)

        # Reuse the established SQLite readback fixture.
        from test_e36_decision_projection import E36DecisionTests

        reader = E36DecisionTests()
        reader.fixture = fixture

        with patch.object(
            InvocationLedger,
            "execute_rag",
            execute_v2
        ):
            record, decision = reader.saved()

        projection = decision["e36_evidence"]

        self.assertEqual(
            projection["version"], "E36_TECHNICAL_V2"
        )

        self.assertEqual(
            record["e36_projection_sha256"],
            digest(projection)
        )

        self.assertTrue(all(
            r["prompt_version"] == "E36_V2"
            for r in record["invocations"]
        ))


if __name__ == "__main__":
    unittest.main(verbosity=2)
