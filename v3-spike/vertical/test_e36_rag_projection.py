import unittest

from copy import deepcopy

import test_e36_real_history as historical
import test_historical_rag_context as rag_fixture

from enterprise_context import digest
from rag_model_advisory import prepare, wire_projection
from e36_rag_projection import project, project_wire
from e36_context_budget import canonical


class E36ProjectionTests(unittest.TestCase):

    def setUp(self):
        fixture = historical.E36RealHistoryTests()
        fixture.setUp()

        self.history = fixture.history
        self.items = list(fixture.items.values())

        rag = rag_fixture.HistoricalRagTest()
        rag.setUp()

        self.context = prepare(
            self.history, rag.clock
        )

    def projection(self, items=None, **kwargs):
        return project(
            self.history,
            self.context,
            self.items if items is None else items,
            **kwargs
        )

    def wire(self, context):
        wire, maps, reverse = wire_projection(context)
        return project_wire(context, wire, maps)

    def test_verified_availability(self):
        context = self.projection()

        rows = context["candidates"][0][
            "e36_evidence_availability"
        ]

        self.assertEqual(len(rows), 2)
        self.assertTrue(all(
            r["status"] == "VERIFIED"
            for r in rows
        ))

    def test_missing_availability(self):
        context = self.projection(self.items[:1])

        statuses = {
            r["status"]
            for r in context["candidates"][0][
                "e36_evidence_availability"
            ]
        }

        self.assertEqual(
            statuses, {"VERIFIED", "NOT_RETRIEVED"}
        )

    def test_omitted_availability(self):
        items = deepcopy(self.items)

        items[0].update(
            status="BUDGET_EXCEEDED",
            payload=None,
            integrity_verified=False
        )

        context = self.projection(items)

        statuses = {
            r["status"]
            for r in context["candidates"][0][
                "e36_evidence_availability"
            ]
        }

        self.assertEqual(
            statuses, {"VERIFIED", "OMITTED"}
        )

    def test_no_raw_payload(self):
        context = self.projection()
        wire = self.wire(context)

        for result in (context, wire):
            raw = canonical(result)

            self.assertNotIn(b"x" * 1000, raw)
            self.assertNotIn(b'"payload":', raw)
            self.assertNotIn(b'"message":', raw)

    def test_aliases_preserved(self):
        context = self.projection()
        wire = self.wire(context)

        candidate = wire["candidates"][0]

        self.assertEqual(
            sorted(
                r["evidence_id"]
                for r in candidate[
                    "e36_evidence_availability"
                ]
            ),
            sorted(candidate["evidence_ids"])
        )

        self.assertEqual(
            candidate["evidence_ids"], ["E001", "E002"]
        )

    def test_reference_context_unchanged(self):
        context = self.projection()

        self.assertEqual(
            context["candidates"][0]["reference_context"],
            self.context["candidates"][0]["reference_context"]
        )

    def test_correlation_unchanged(self):
        context = self.projection()

        self.assertEqual(
            context["correlation_sha256"],
            digest(self.history)
        )

        self.assertEqual(
            context["rag_sha256"],
            self.context["rag_sha256"]
        )

    def test_foreign_context_refused(self):
        self.context["correlation_sha256"] = "0" * 64

        with self.assertRaises(ValueError):
            self.projection()

    def test_foreign_candidate_refused(self):
        self.context["candidates"][0][
            "candidate_id"
        ] = "HC-FOREIGN"

        with self.assertRaises(ValueError):
            self.projection()

    def test_foreign_evidence_refused(self):
        self.context["candidates"][0][
            "evidence_ids"
        ] = ["EVD-" + "F" * 16]

        with self.assertRaises(ValueError):
            self.projection()

    def test_production_refused(self):
        self.context["production_authorized"] = True

        with self.assertRaises(ValueError):
            self.projection()

    def test_invalid_wire_status_refused(self):
        context = self.projection()

        context["candidates"][0][
            "e36_evidence_availability"
        ][0]["status"] = "ALLOW"

        with self.assertRaises(ValueError):
            self.wire(context)

    def test_original_context_unchanged(self):
        original = deepcopy(self.context)
        self.wire(self.projection())

        self.assertEqual(self.context, original)

    def test_deterministic_projection(self):
        first = self.projection()
        second = self.projection()

        self.assertEqual(first, second)
        self.assertEqual(
            self.wire(first), self.wire(second)
        )

    def test_budget_refused(self):
        with self.assertRaises(ValueError):
            self.projection(byte_budget=10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
