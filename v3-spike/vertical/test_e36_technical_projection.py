import unittest

from copy import deepcopy
from unittest.mock import patch

from test_e36_native_observations import E36NativeObservationTests
from e36_technical_projection import (
    project_technical,
    project_technical_wire,
    VERSION
)


class E36TechnicalProjectionTests(unittest.TestCase):

    def setUp(self):
        fixture = E36NativeObservationTests()
        fixture.setUp()

        self.item = fixture.build()
        self.ref = deepcopy(fixture.reference)
        self.eid = self.ref["evidence_id"]

        self.baseline = {
            "analyst": {
                "hypotheses": [{
                    "hypothesis_id": "HC-fixture",
                    "candidate": {
                        "dependency_resource": fixture.resource,
                        "dependent_resource": "NODE-CI-ENT-APP-PAY"
                    },
                    "dependency_evidence": [self.ref],
                    "dependent_evidence": []
                }]
            }
        }

        self.metadata = {
            "e36_projection_version": "E36_METADATA_V1",
            "production_authorized": False,
            "candidates": [{
                "candidate_id": "HC-fixture",
                "evidence_ids": [self.eid],
                "e36_evidence_availability": [{
                    "evidence_id": self.eid,
                    "status": "VERIFIED"
                }]
            }]
        }

        self.maps = {
            "candidate_id": {"HC-fixture": "C001"},
            "evidence_ids": {self.eid: "E001"}
        }

        self.wire = {
            "candidates": [{
                "candidate_id": "C001",
                "evidence_ids": ["E001"]
            }]
        }

    def project(self):
        with patch(
            "e36_technical_projection.assess",
            return_value=self.baseline
        ), patch(
            "e36_technical_projection.project",
            return_value=deepcopy(self.metadata)
        ):
            return project_technical({}, {}, [self.item])

    def observations(self):
        return self.project()["candidates"][0][
            "e36_technical_observations"
        ]

    def test_native_measurement(self):
        rows = self.observations()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["value"], 850.5)
        self.assertTrue(rows[0]["measurement_verified"])
        self.assertFalse(rows[0]["causality_established"])

    def test_version(self):
        self.assertEqual(
            self.project()["e36_projection_version"], VERSION
        )

    def test_wire_alias(self):
        wire = project_technical_wire(
            self.project(), self.wire, self.maps
        )

        row = wire["candidates"][0][
            "e36_technical_observations"
        ][0]

        self.assertEqual(row["evidence_id"], "E001")
        self.assertNotIn(self.eid, str(wire))

    def test_omitted_evidence(self):
        self.metadata["candidates"][0][
            "e36_evidence_availability"
        ][0]["status"] = "OMITTED"

        self.assertEqual(self.observations(), [])

    def test_missing_evidence(self):
        self.metadata["candidates"][0][
            "e36_evidence_availability"
        ][0]["status"] = "NOT_RETRIEVED"

        self.assertEqual(self.observations(), [])

    def test_corrupted_payload(self):
        self.item["payload"]["signal"][
            "observation"
        ]["value"] = 1

        with self.assertRaises(ValueError):
            self.project()

    def test_wrong_resource(self):
        self.baseline["analyst"]["hypotheses"][0][
            "candidate"
        ]["dependency_resource"] = "NODE-CI-FOREIGN"

        with self.assertRaises(ValueError):
            self.project()

    def test_no_raw_payload(self):
        result = str(self.project())

        for key in ("samples_ms", "enterprise", "payload"):
            self.assertNotIn(key, result)

    def test_deterministic(self):
        self.assertEqual(self.project(), self.project())

    def test_input_unchanged(self):
        original = deepcopy(self.item)
        self.project()
        self.assertEqual(self.item, original)

    def test_wire_unbound_observation(self):
        context = self.project()

        context["candidates"][0][
            "e36_technical_observations"
        ][0]["evidence_id"] = "FOREIGN"

        with self.assertRaises(ValueError):
            project_technical_wire(
                context, self.wire, self.maps
            )

    def test_budget(self):
        self.metadata["oversized"] = "x" * 32768

        with self.assertRaises(ValueError):
            self.project()


if __name__ == "__main__":
    unittest.main(verbosity=2)
