import unittest
from copy import deepcopy

from enterprise_context import digest
from e36_decision_projection import (
    project_e36,
    validate_e36_projection
)


class E36V2DecisionTests(unittest.TestCase):

    def setUp(self):
        self.eid = "EVD-" + "A" * 16
        self.cid = "HC-fixture"

        self.observation = {
            "evidence_id": self.eid,
            "metric": "latency_ms",
            "phase": "incident",
            "value": 850.5,
            "unit": "ms",
            "measurement_verified": True,
            "causality_established": False
        }

        self.context = {
            "e36_projection_version": "E36_TECHNICAL_V2",
            "production_authorized": False,
            "correlation_sha256": "a" * 64,
            "e36_binding_sha256": "b" * 64,
            "candidates": [{
                "candidate_id": self.cid,
                "e36_evidence_availability": [{
                    "evidence_id": self.eid,
                    "status": "VERIFIED"
                }],
                "e36_technical_observations": [
                    self.observation
                ]
            }]
        }

        self.record = {
            "correlation_sha256": "a" * 64,
            "invocations": [
                {"prompt_version": "E36_V2"},
                {"prompt_version": "E36_V2"}
            ]
        }

        self.decision = {
            "analyst": {
                "candidate_id": self.cid,
                "evidence_ids": [self.eid]
            },
            "critic": {
                "candidate_id": self.cid,
                "evidence_ids": [self.eid]
            }
        }

    def project(self):
        sha = digest(self.context)

        self.record["context_sha256"] = sha
        self.decision["context_sha256"] = sha

        return project_e36(
            self.record,
            self.context,
            self.decision
        )

    def bind(self):
        value = self.project()
        self.record["e36_projection_sha256"] = digest(value)
        self.decision["e36_evidence"] = value
        return value

    def test_v2_measurement_persisted(self):
        value = self.bind()

        self.assertEqual(
            value["version"], "E36_TECHNICAL_V2"
        )

        self.assertEqual(
            value["candidates"][0]["technical_observations"],
            [self.observation]
        )

        validate_e36_projection(
            self.decision, self.record
        )

    def test_mixed_versions_refused(self):
        self.record["invocations"][1]["prompt_version"] = "E36_V1"

        with self.assertRaises(ValueError):
            self.project()

    def test_foreign_observation_refused(self):
        self.observation["evidence_id"] = "EVD-" + "B" * 16

        with self.assertRaises(ValueError):
            self.project()

    def test_raw_samples_refused(self):
        self.observation["samples_ms"] = [1, 2, 3, 4, 5]

        with self.assertRaises(ValueError):
            self.project()

    def test_unverified_measurement_refused(self):
        self.observation["measurement_verified"] = False

        with self.assertRaises(ValueError):
            self.project()

    def test_causality_refused(self):
        self.observation["causality_established"] = True

        with self.assertRaises(ValueError):
            self.project()

    def test_omitted_evidence_refused(self):
        self.context["candidates"][0][
            "e36_evidence_availability"
        ][0]["status"] = "OMITTED"

        with self.assertRaises(ValueError):
            self.project()

    def test_duplicate_observation_refused(self):
        self.context["candidates"][0][
            "e36_technical_observations"
        ].append(deepcopy(self.observation))

        with self.assertRaises(ValueError):
            self.project()

    def test_measurement_tampering_refused(self):
        value = self.bind()

        value["candidates"][0][
            "technical_observations"
        ][0]["value"] = 100

        with self.assertRaises(ValueError):
            validate_e36_projection(
                self.decision, self.record
            )

    def test_abstention_no_selected_observations(self):
        self.decision["analyst"] = None
        self.decision["critic"] = None

        self.assertEqual(
            self.project()["candidates"], []
        )

    def test_empty_measurements_allowed(self):
        self.context["candidates"][0][
            "e36_technical_observations"
        ] = []

        self.assertEqual(
            self.project()["candidates"][0][
                "technical_observations"
            ],
            []
        )

    def test_legacy_metadata_unchanged(self):
        self.context["e36_projection_version"] = "E36_METADATA_V1"

        for row in self.record["invocations"]:
            row["prompt_version"] = "E36_V1"

        value = self.project()

        self.assertEqual(
            value["version"], "E36_METADATA_V1"
        )

        self.assertNotIn(
            "technical_observations",
            value["candidates"][0]
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
