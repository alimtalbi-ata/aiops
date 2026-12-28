import unittest

from copy import deepcopy
from unittest.mock import patch

import test_historical_analyst_critic as historical

from historical_analyst_critic import assess
from e36_evidence_collector import collect
from e36_historical_binding import bind_historical_evidence
from e36_context_budget import canonical
from enterprise_context import digest
from test_e36_historical_binding import evidence


class E36RealHistoryTests(unittest.TestCase):

    def setUp(self):
        self.history = deepcopy(
            historical.HistoricalAnalystCriticTest().history()
        )

        self.items = {}

        for group in self.history["groups"]:
            for signal in group["signals"]:
                for ref in signal["evidence_refs"]:
                    item = evidence(
                        ref["run_id"],
                        len(self.items) + 1
                    )

                    ref["evidence_id"] = item["evidence_id"]
                    ref["payload_hash"] = item["payload_hash"]

                    self.items[
                        (item["run_id"], item["evidence_id"])
                    ] = item

        self.baseline = assess(self.history)["analyst"]

        self.assertEqual(len(self.items), 2)
        self.assertEqual(len(self.baseline["hypotheses"]), 1)

    def retrieve(
        self, port, token, rid, eid, sha, **kwargs
    ):
        item = deepcopy(self.items[(rid, eid)])

        self.assertEqual(item["payload_hash"], sha)
        self.assertLessEqual(
            item["total_bytes"], kwargs["byte_budget"]
        )

        return item

    def run_collect(self, **kwargs):
        with patch(
            "e36_evidence_collector.retrieve_verified_evidence",
            side_effect=self.retrieve
        ) as fetch:
            result = collect(
                self.history, 18112, "T" * 48, **kwargs
            )

        return result, fetch.call_count

    def test_real_historical_collection(self):
        result, calls = self.run_collect()

        self.assertEqual(calls, 2)
        self.assertEqual(
            result["receipt"]["reference_count"], 2
        )
        self.assertEqual(
            result["binding"]["correlation_sha256"],
            digest(self.history)
        )
        self.assertEqual(
            result["binding"]["missing"], []
        )

    def test_candidate_identity_preserved(self):
        result, _ = self.run_collect()

        expected = self.baseline["hypotheses"][0]

        actual = result["binding"]["candidates"][0]

        self.assertEqual(
            actual["candidate_id"],
            expected["hypothesis_id"]
        )

        self.assertEqual(
            len(actual["evidence_refs"]), 2
        )

    def test_no_operational_authority(self):
        result, _ = self.run_collect()

        binding = result["binding"]

        self.assertEqual(binding["root_cause"], "UNKNOWN")
        self.assertEqual(binding["operational_decision"], "DENY")
        self.assertIs(binding["production_authorized"], False)
        self.assertIs(binding["causality_established"], False)

    def test_foreign_evidence_refused(self):
        items = list(self.items.values())
        items.append(evidence(
            self.history["run_ids"][0], 99
        ))

        with self.assertRaises(ValueError):
            bind_historical_evidence(self.history, items)

    def test_corrupted_payload_refused(self):
        items = deepcopy(list(self.items.values()))
        items[0]["payload"]["message"] = "modified"

        with self.assertRaises(ValueError):
            bind_historical_evidence(self.history, items)

    def test_original_history_unchanged(self):
        original = deepcopy(self.history)
        self.run_collect()
        self.assertEqual(self.history, original)

    def test_deterministic_collection(self):
        first, _ = self.run_collect()
        second, _ = self.run_collect()

        self.assertEqual(first, second)

    def test_bounded_context(self):
        result, _ = self.run_collect(
            context_budget=2000
        )

        self.assertLessEqual(
            len(canonical(result["binding"])), 2000
        )

    def test_untrusted_history_refused(self):
        self.history["production_authorized"] = True

        with patch(
            "e36_evidence_collector.retrieve_verified_evidence"
        ) as fetch:
            with self.assertRaises(ValueError):
                collect(self.history, 18112, "T" * 48)

            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
