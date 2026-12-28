import unittest

from copy import deepcopy

import test_e36_real_history as historical
import test_rag_model_advisory as rag_fixture

from rag_model_advisory import review_with_rag
from enterprise_context import digest
from e36_context_budget import canonical


class E36ModelIntegrationTests(unittest.TestCase):

    def setUp(self):
        fixture = historical.E36RealHistoryTests()
        fixture.setUp()

        self.history = fixture.history
        self.items = list(fixture.items.values())

        rag = rag_fixture.RagModelTest()
        rag.setUp()

        self.clock = rag.clock

    def review(self, *, enabled=True, items=None,
               analyst=None, critic=None):

        captured = []

        options = {
            "context_sink": captured.append
        }

        if enabled:
            options["e36_retrieved"] = (
                self.items if items is None else items
            )

        with rag_fixture.provider(
            "fixture-a", "ANALYST", analyst
        ) as (a, ar), rag_fixture.provider(
            "fixture-c", "CRITIC", critic
        ) as (c, cr):

            result = review_with_rag(
                self.history, self.clock, a, c,
                **options
            )

        return result, ar, cr, captured

    def test_both_models_receive_e36(self):
        result, ar, cr, captured = self.review()

        self.assertEqual(len(ar), 1)
        self.assertEqual(len(cr), 1)
        self.assertEqual(len(captured), 1)

        for payload in (ar[0], cr[0]):
            self.assertEqual(
                payload["e36_projection_version"],
                "E36_METADATA_V1"
            )

            rows = payload["candidates"][0][
                "e36_evidence_availability"
            ]

            self.assertEqual(len(rows), 2)
            self.assertTrue(all(
                r["status"] == "VERIFIED"
                for r in rows
            ))

        self.assertEqual(
            result["state"], "CANDIDATE_ONLY"
        )

    def test_legacy_mode_unchanged(self):
        result, ar, cr, captured = self.review(
            enabled=False
        )

        for payload in (ar[0], cr[0], captured[0]):
            self.assertNotIn(
                "e36_projection_version", payload
            )

        self.assertEqual(
            result["state"], "CANDIDATE_ONLY"
        )

    def test_context_digest(self):
        result, _, _, captured = self.review()

        self.assertEqual(
            result["context_sha256"],
            digest(captured[0])
        )

        self.assertIn(
            "e36_binding_sha256", captured[0]
        )

    def test_independent_critic(self):
        result, _, cr, _ = self.review(
            critic=lambda o: o.update(
                verdict="CHALLENGE_CANDIDATE"
            )
        )

        self.assertEqual(
            result["state"], "DISPUTED"
        )

        self.assertEqual(
            result["critic"]["verdict"],
            "CHALLENGE_CANDIDATE"
        )

        self.assertNotIn(
            "verdict", cr[0]["analyst_selection"]
        )

    def test_analyst_fabrication_rejected(self):
        result, ar, cr, _ = self.review(
            analyst=lambda o: o.update(
                evidence_ids=["E999"]
            )
        )

        self.assertEqual(len(ar), 1)
        self.assertEqual(cr, [])
        self.assertEqual(result["state"], "UNKNOWN")
        self.assertEqual(
            result["invocations"][0]["status"],
            "REJECTED"
        )

    def test_critic_fabrication_rejected(self):
        result, _, cr, _ = self.review(
            critic=lambda o: o.update(
                evidence_ids=["E999"]
            )
        )

        self.assertEqual(len(cr), 1)
        self.assertEqual(result["state"], "UNKNOWN")
        self.assertEqual(
            result["invocations"][1]["status"],
            "REJECTED"
        )

    def test_missing_evidence_visible(self):
        _, ar, cr, _ = self.review(
            items=self.items[:1]
        )

        for payload in (ar[0], cr[0]):
            rows = payload["candidates"][0][
                "e36_evidence_availability"
            ]

            self.assertEqual(
                {r["status"] for r in rows},
                {"VERIFIED", "NOT_RETRIEVED"}
            )

    def test_empty_collection_visible(self):
        _, ar, cr, _ = self.review(items=[])

        for payload in (ar[0], cr[0]):
            rows = payload["candidates"][0][
                "e36_evidence_availability"
            ]

            self.assertTrue(all(
                r["status"] == "NOT_RETRIEVED"
                for r in rows
            ))

    def test_no_raw_payload(self):
        result, ar, cr, captured = self.review()

        for payload in (
            result, ar[0], cr[0], captured[0]
        ):
            raw = canonical(payload)

            self.assertNotIn(b'"payload":', raw)
            self.assertNotIn(b'"message":', raw)
            self.assertNotIn(b"x" * 1000, raw)

    def test_corrupted_evidence_stops_models(self):
        items = deepcopy(self.items)
        items[0]["payload"]["message"] = "modified"

        with rag_fixture.provider(
            "fixture-a", "ANALYST"
        ) as (a, ar), rag_fixture.provider(
            "fixture-c", "CRITIC"
        ) as (c, cr):

            with self.assertRaises(ValueError):
                review_with_rag(
                    self.history, self.clock, a, c,
                    e36_retrieved=items
                )

            self.assertEqual(ar, [])
            self.assertEqual(cr, [])

    def test_operational_authority_denied(self):
        result, _, _, _ = self.review()

        self.assertEqual(
            result["operational_decision"], "DENY"
        )
        self.assertEqual(result["root_cause"], "UNKNOWN")
        self.assertIs(
            result["production_authorized"], False
        )
        self.assertIs(
            result["causality_established"], False
        )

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
