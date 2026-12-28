import unittest
from copy import deepcopy
from unittest.mock import patch

import test_e36_rag_projection as fixture

from e36_rag_projection import project
from e36_historical_binding import bind_historical_evidence


class E36CrossRunTests(unittest.TestCase):

    def setUp(self):
        self.fixture = fixture.E36ProjectionTests()
        self.fixture.setUp()

    def test_cross_run_collision_refused(self):
        f = self.fixture
        context = deepcopy(f.context)
        binding = bind_historical_evidence(f.history, [])

        second = deepcopy(binding["candidates"][0])
        second["candidate_id"] = "HC-SECOND"
        second["evidence_refs"][0]["run_id"] = (
            "RUN-" + "F" * 16
        )
        binding["candidates"].append(second)

        candidate = deepcopy(context["candidates"][0])
        candidate["candidate_id"] = "HC-SECOND"
        context["candidates"].append(candidate)

        with patch(
            "e36_rag_projection.bind_historical_evidence",
            return_value=binding
        ):
            with self.assertRaisesRegex(
                ValueError,
                "ambiguous cross-run E36 evidence"
            ):
                project(f.history, context, [])

    def test_normal_projection_preserved(self):
        f = self.fixture
        result = project(f.history, f.context, [])

        self.assertEqual(
            result["e36_projection_version"],
            "E36_METADATA_V1"
        )

        for candidate in result["candidates"]:
            self.assertTrue(all(
                row["status"] == "NOT_RETRIEVED"
                for row in candidate[
                    "e36_evidence_availability"
                ]
            ))


if __name__ == "__main__":
    unittest.main(verbosity=2)
