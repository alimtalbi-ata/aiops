import unittest
from copy import deepcopy

import test_e36_model_integration as model_fixture
import test_e36_native_observations as native_fixture
import test_rag_model_advisory as rag_fixture

from ingestion_demo import ingest
from historical_analyst_critic import assess
from enterprise_context import digest
from e36_context_budget import canonical
from rag_model_advisory import review_with_rag


class E36V2NativeChainTests(unittest.TestCase):

    def setUp(self):
        fixture = model_fixture.E36ModelIntegrationTests()
        fixture.setUp()

        self.history = deepcopy(fixture.history)
        self.clock = fixture.clock
        self.items = deepcopy(fixture.items)

        native = native_fixture.E36NativeObservationTests()
        native.setUp()

        baseline = assess(self.history)["analyst"]
        hypothesis = baseline["hypotheses"][0]

        resource = hypothesis["candidate"][
            "dependency_resource"
        ]

        target = hypothesis["dependency_evidence"][0]

        item = next(
            i for i in self.items
            if i["run_id"] == target["run_id"]
            and i["evidence_id"] == target["evidence_id"]
        )

        raw = {
            "id": target["event_id"],
            "kind": "metric",
            "source": "latency",
            "resource": resource,
            "tenant": "synthetic-demo",
            "synthetic": True,
            "severity": "warning",
            "observation": {
                "metric": "latency_ms",
                "phase": "incident",
                "value": 850.5
            },
            "enterprise": {
                "occurred_at": target["occurred_at"],
                "asset_id": "NODE-CI-ENT-ASSET-PAR",
                "measurement": {
                    "classification": "MEASURED_SYNTHETIC_LAB",
                    "method": "HTTP_MONOTONIC_MEDIAN_5",
                    "samples_ms": [840, 850, 850.5, 860, 900]
                }
            }
        }

        signal = ingest([raw])["incidents"][0]["evidence"][0]

        payload = {
            "run_id": target["run_id"],
            "incident_id": target["incident_id"],
            "resource": resource,
            "signal": signal
        }

        item["payload"] = payload
        item["payload_hash"] = digest(payload)
        item["total_bytes"] = len(canonical(payload))

        self.eid = item["evidence_id"]

        updated = 0

        for group in self.history["groups"]:
            for stored in group["signals"]:
                for ref in stored["evidence_refs"]:
                    if (
                        ref["run_id"] == target["run_id"]
                        and ref["evidence_id"] == self.eid
                    ):
                        ref["payload_hash"] = item["payload_hash"]

                        # Historical assessment reads these
                        # fields from the parent signal.
                        stored["sha256"] = signal["sha256"]
                        stored["source"] = signal["source"]
                        stored["event_id"] = signal["event_id"]
                        stored["occurred_at"] = signal[
                            "enterprise"
                        ]["occurred_at"]

                        updated += 1

        self.assertGreater(updated, 0)

    def review(self, *, items=None, critic=None):
        captured = []

        with rag_fixture.provider(
            "fixture-a", "ANALYST"
        ) as (a, ar), rag_fixture.provider(
            "fixture-c", "CRITIC", critic
        ) as (c, cr):

            result = review_with_rag(
                self.history,
                self.clock,
                a, c,
                e36_retrieved=(
                    self.items if items is None else items
                ),
                e36_technical=True,
                context_sink=captured.append
            )

        return result, ar, cr, captured

    def test_native_measurement_reaches_both_models(self):
        result, ar, cr, captured = self.review()

        self.assertEqual(len(ar), 1)
        self.assertEqual(len(cr), 1)

        for payload in (ar[0], cr[0], captured[0]):
            rows = [
                row
                for candidate in payload["candidates"]
                for row in candidate["e36_technical_observations"]
            ]

            self.assertTrue(rows)

            self.assertTrue(any(
                row["value"] == 850.5
                and row["unit"] == "ms"
                and row["measurement_verified"] is True
                and row["causality_established"] is False
                for row in rows
            ))

        self.assertEqual(result["state"], "CANDIDATE_ONLY")

    def test_raw_samples_not_transmitted(self):
        _, ar, cr, captured = self.review()

        for payload in (ar[0], cr[0], captured[0]):
            raw = canonical(payload)

            self.assertNotIn(b'"samples_ms":', raw)
            self.assertNotIn(b'"payload":', raw)
            self.assertNotIn(b'"signal":', raw)

    def test_critic_can_dispute_measurement_context(self):
        result, _, cr, _ = self.review(
            critic=lambda o: o.update(
                verdict="CHALLENGE_CANDIDATE"
            )
        )

        self.assertEqual(len(cr), 1)
        self.assertEqual(result["state"], "DISPUTED")
        self.assertEqual(result["root_cause"], "UNKNOWN")

    def test_missing_native_evidence_not_invented(self):
        items = [
            i for i in self.items
            if i["evidence_id"] != self.eid
        ]

        _, ar, cr, _ = self.review(items=items)

        for payload in (ar[0], cr[0]):
            for candidate in payload["candidates"]:
                self.assertEqual(
                    candidate["e36_technical_observations"],
                    []
                )

    def test_no_operational_authority(self):
        result, _, _, _ = self.review()

        self.assertEqual(result["operational_decision"], "DENY")
        self.assertIs(result["production_authorized"], False)
        self.assertIs(result["causality_established"], False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
