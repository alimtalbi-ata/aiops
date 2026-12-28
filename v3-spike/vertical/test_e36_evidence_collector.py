import unittest

from copy import deepcopy
from unittest.mock import patch

from enterprise_context import digest
from e36_evidence_collector import collect
from e36_context_budget import canonical
from test_e36_historical_binding import (
    evidence, reference, RUN_A, RUN_B
)


class E36CollectorTests(unittest.TestCase):

    def setUp(self):
        self.a = evidence(RUN_A, 1)
        self.b = evidence(RUN_B, 2)

        self.baseline = {
            "correlation_sha256": "a" * 64,
            "candidates_truncated": False,
            "hypotheses": [{
                "hypothesis_id": "HC-TEST",
                "dependency_evidence": [reference(self.a)],
                "dependent_evidence": [reference(self.b)]
            }]
        }

        for module in (
            "e36_evidence_collector",
            "e36_historical_binding"
        ):
            mock = patch(
                module + ".assess",
                return_value={"analyst": self.baseline}
            )
            mock.start()
            self.addCleanup(mock.stop)

        mock = patch(
            "e36_evidence_collector.retrieve_verified_evidence",
            side_effect=self.retrieve
        )
        self.fetch = mock.start()
        self.addCleanup(mock.stop)

    def retrieve(
        self, port, token, rid, eid, sha, **kwargs
    ):
        item = deepcopy(next(
            i for i in (self.a, self.b)
            if i["run_id"] == rid
            and i["evidence_id"] == eid
        ))

        self.assertEqual(item["payload_hash"], sha)

        if item["total_bytes"] > kwargs["byte_budget"]:
            item.update(
                status="BUDGET_EXCEEDED",
                payload=None,
                integrity_verified=False
            )

        return item

    def run_collect(self, **kwargs):
        return collect(
            {}, 18112, "T" * 48, **kwargs
        )

    def test_complete_collection(self):
        result = self.run_collect()
        receipt = result["receipt"]

        self.assertEqual(receipt["reference_count"], 2)
        self.assertEqual(receipt["retrieved_count"], 2)
        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual(result["binding"]["missing"], [])
        self.assertEqual(receipt["operational_decision"], "DENY")
        self.assertIs(receipt["production_authorized"], False)

    def test_receipt_integrity(self):
        result = self.run_collect()

        self.assertEqual(
            result["receipt_sha256"],
            digest(result["receipt"])
        )

        self.assertEqual(
            result["receipt"]["binding_sha256"],
            result["binding"]["binding_sha256"]
        )

    def test_cumulative_budget(self):
        size = self.a["total_bytes"]

        result = self.run_collect(
            download_budget=size * 2
        )

        self.assertEqual(
            result["receipt"]["verified_payload_bytes"],
            size * 2
        )

        self.assertEqual(
            result["receipt"]["remaining_budget"], 0
        )

        calls = self.fetch.call_args_list

        self.assertEqual(
            calls[0].kwargs["byte_budget"], size * 2
        )

        self.assertEqual(
            calls[1].kwargs["byte_budget"], size
        )

    def test_budget_exhaustion(self):
        result = self.run_collect(
            download_budget=self.a["total_bytes"]
        )

        self.assertEqual(self.fetch.call_count, 1)

        self.assertEqual(
            result["receipt"]["skipped"][0]["reason"],
            "DOWNLOAD_BUDGET"
        )

        self.assertEqual(
            result["binding"]["missing"],
            [reference(self.b)]
        )

    def test_oversized_first_evidence(self):
        result = self.run_collect(download_budget=100)

        self.assertEqual(self.fetch.call_count, 1)

        self.assertEqual(
            result["receipt"]["verified_payload_bytes"], 0
        )

        self.assertEqual(
            result["receipt"]["remaining_budget"], 0
        )

        self.assertEqual(
            result["binding"]["runs"][0]["omitted"][0]["reason"],
            "RETRIEVAL_BUDGET"
        )

    def test_deduplication(self):
        hypothesis = deepcopy(
            self.baseline["hypotheses"][0]
        )

        hypothesis["hypothesis_id"] = "HC-SECOND"
        self.baseline["hypotheses"].append(hypothesis)

        result = self.run_collect()

        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual(
            len(result["binding"]["candidates"]), 2
        )

    def test_conflicting_hash(self):
        ref = reference(self.a)
        ref["payload_hash"] = "0" * 64

        self.baseline["hypotheses"][0][
            "dependency_evidence"
        ].append(ref)

        with self.assertRaises(ValueError):
            self.run_collect()

        self.fetch.assert_not_called()

    def test_partial_history(self):
        self.baseline["candidates_truncated"] = True

        with self.assertRaises(ValueError):
            self.run_collect()

        self.fetch.assert_not_called()

    def test_empty_history(self):
        self.baseline["hypotheses"] = []

        result = self.run_collect()

        self.fetch.assert_not_called()
        self.assertEqual(
            result["receipt"]["reference_count"], 0
        )

    def test_invalid_budget(self):
        for options in (
            {"download_budget": 0},
            {"download_budget": 65537},
            {"context_budget": 0},
            {"deadline_seconds": 61},
            {"deadline_seconds": True}
        ):
            with self.subTest(options=options):
                with self.assertRaises(ValueError):
                    self.run_collect(**options)

        self.fetch.assert_not_called()

    def test_deadline_before_download(self):
        with patch(
            "e36_evidence_collector.monotonic",
            side_effect=[100.0, 130.0, 130.0]
        ):
            result = self.run_collect()

        self.fetch.assert_not_called()

        self.assertEqual(
            len(result["receipt"]["skipped"]), 2
        )

        self.assertTrue(all(
            i["reason"] == "COLLECTION_DEADLINE"
            for i in result["receipt"]["skipped"]
        ))

    def test_deadline_during_download(self):
        with patch(
            "e36_evidence_collector.monotonic",
            side_effect=[100.0, 101.0, 131.0]
        ):
            with self.assertRaises(ValueError):
                self.run_collect()

        self.assertEqual(self.fetch.call_count, 1)

    def test_shared_deadline(self):
        with patch(
            "e36_evidence_collector.monotonic",
            side_effect=[
                100.0, 101.0, 105.0,
                106.0, 110.0
            ]
        ):
            self.run_collect()

        calls = self.fetch.call_args_list

        self.assertEqual(
            calls[0].kwargs["deadline_seconds"], 29
        )

        self.assertEqual(
            calls[1].kwargs["deadline_seconds"], 24
        )

    def test_transport_failure_stops(self):
        self.fetch.side_effect = ValueError(
            "transport refused"
        )

        with self.assertRaises(ValueError):
            self.run_collect()

        self.assertEqual(self.fetch.call_count, 1)

    def test_context_budget(self):
        result = self.run_collect(context_budget=2000)

        self.assertLessEqual(
            len(canonical(result["binding"])), 2000
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
