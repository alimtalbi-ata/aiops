import unittest
import tempfile

from copy import deepcopy
from contextlib import closing
from unittest.mock import patch

import test_e36_real_history as historical
import test_rag_model_advisory as rag_fixture

from ai_invocation_ledger import (
    InvocationLedger,
    validate_record,
    validate_rag_receipt,
)
from dgx_fallback_router import lab_pair
from rag_model_advisory import DGX_MODEL
from e36_context_budget import canonical


class E36LedgerTests(unittest.TestCase):

    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)

        self.ledger = InvocationLedger(self.root.name)

        fixture = historical.E36RealHistoryTests()
        fixture.setUp()

        self.history = fixture.history
        self.items = list(fixture.items.values())

        rag = rag_fixture.RagModelTest()
        rag.setUp()

        self.docs = rag.docs

    def execute(self, enabled=True, critic=None):
        options = {}

        if enabled:
            options["e36_retrieved"] = self.items

        with patch.object(
            self.ledger.clock,
            "historical_documents",
            side_effect=self.docs
        ), rag_fixture.provider(
            "fixture-a", "ANALYST"
        ) as (a, ar), rag_fixture.provider(
            "fixture-c", "CRITIC", critic
        ) as (c, cr):

            result = self.ledger.execute_rag(
                self.history, a, c, **options
            )

        return result

    def record(self, enabled=True):
        result = self.execute(enabled)
        return self.ledger.read(
            result["review_id"]
        )["record"]

    def routed_receipt(self, version="E36_V1"):
        record = self.record()
        a, _ = lab_pair()

        final = deepcopy(record["invocations"][0])
        final["model"] = a["model"]
        final["prompt_version"] = version

        primary = deepcopy(final)
        primary["model"] = DGX_MODEL
        primary["status"] = "UNAVAILABLE_OR_INVALID"

        final["dgx_attempt"] = primary

        return final

    def test_e36_version_persisted(self):
        record = self.record()

        self.assertEqual(
            len(record["invocations"]), 2
        )

        self.assertEqual(
            {r["prompt_version"]
             for r in record["invocations"]},
            {"E36_V1"}
        )

    def test_legacy_version_preserved(self):
        record = self.record(enabled=False)

        self.assertEqual(
            {r["prompt_version"]
             for r in record["invocations"]},
            {"E25_V5"}
        )

    def test_reopen_and_readback(self):
        result = self.execute()
        ident = result["review_id"]

        reopened = InvocationLedger(self.root.name)

        saved = reopened.read(ident)
        handoff = reopened.read_decision(ident)

        self.assertEqual(
            saved["receipt_sha256"],
            result["receipt_sha256"]
        )

        self.assertEqual(
            handoff["decision"]["context_sha256"],
            result["assessment"]["context_sha256"]
        )

        self.assertEqual(
            handoff["decision"]["operational_decision"],
            "DENY"
        )

        self.assertIs(
            handoff["decision"]["action_authorized"],
            False
        )

    def test_backup_restore(self):
        result = self.execute()
        ident = result["review_id"]

        with tempfile.TemporaryDirectory() as restored:
            copy = InvocationLedger(restored)

            with closing(
                self.ledger.clock.connect()
            ) as src, closing(
                copy.clock.connect()
            ) as dst:
                src.backup(dst)

            self.assertEqual(
                copy.read(ident),
                self.ledger.read(ident)
            )

            self.assertEqual(
                copy.read_decision(ident),
                self.ledger.read_decision(ident)
            )

    def test_no_raw_payload_persisted(self):
        result = self.execute()
        ident = result["review_id"]

        for item in (
            self.ledger.read(ident),
            self.ledger.read_decision(ident)
        ):
            raw = canonical(item)

            self.assertNotIn(b'"payload":', raw)
            self.assertNotIn(b'"messages":', raw)
            self.assertNotIn(b'"excerpt":', raw)
            self.assertNotIn(b"x" * 1000, raw)

    def test_critic_dispute_persisted(self):
        result = self.execute(
            critic=lambda o: o.update(
                verdict="CHALLENGE_CANDIDATE"
            )
        )

        decision = self.ledger.read_decision(
            result["review_id"]
        )["decision"]

        self.assertEqual(
            decision["state"], "DISPUTED"
        )

    def test_mixed_review_versions_refused(self):
        record = self.record()

        record["invocations"][1][
            "prompt_version"
        ] = "E25_V5"

        with self.assertRaises(ValueError):
            validate_record(record)

    def test_e36_routing_receipt(self):
        receipt = self.routed_receipt()

        self.assertEqual(
            validate_rag_receipt(receipt),
            receipt
        )

    def test_legacy_routing_receipt(self):
        receipt = self.routed_receipt("E25_V5")

        self.assertEqual(
            validate_rag_receipt(receipt),
            receipt
        )

    def test_mixed_fallback_versions_refused(self):
        receipt = self.routed_receipt()

        receipt["dgx_attempt"][
            "prompt_version"
        ] = "E25_V5"

        with self.assertRaises(ValueError):
            validate_rag_receipt(receipt)

    def test_unknown_routing_version_refused(self):
        receipt = self.routed_receipt("E99_V1")

        with self.assertRaises(ValueError):
            validate_rag_receipt(receipt)

    def test_fallback_after_verdict_refused(self):
        receipt = self.routed_receipt()

        receipt["dgx_attempt"]["status"] = "VALIDATED"

        with self.assertRaises(ValueError):
            validate_rag_receipt(receipt)


if __name__ == "__main__":
    unittest.main(verbosity=2)
