import unittest

from copy import deepcopy

import test_e36_technical_projection as fixture

from e36_technical_projection import project_technical_wire


class E36TechnicalWireSecurityTests(unittest.TestCase):

    def setUp(self):
        self.fixture = fixture.E36TechnicalProjectionTests()
        self.fixture.setUp()

        self.context = self.fixture.project()

        self.rows = self.context["candidates"][0][
            "e36_technical_observations"
        ]

    def wire(self):
        return project_technical_wire(
            self.context,
            self.fixture.wire,
            self.fixture.maps
        )

    def test_valid_measurement(self):
        result = self.wire()
        row = result["candidates"][0][
            "e36_technical_observations"
        ][0]
        self.assertEqual(row["value"], 850.5)
        self.assertEqual(row["evidence_id"], "E001")

    def test_extra_field_refused(self):
        self.rows[0]["message"] = "UNTRUSTED"
        with self.assertRaises(ValueError):
            self.wire()

    def test_raw_samples_refused(self):
        self.rows[0]["samples_ms"] = [1, 2, 3, 4, 5]
        with self.assertRaises(ValueError):
            self.wire()

    def test_duplicate_refused(self):
        self.rows.append(deepcopy(self.rows[0]))
        with self.assertRaises(ValueError):
            self.wire()

    def test_unknown_metric_refused(self):
        self.rows[0]["metric"] = "unknown"
        with self.assertRaises(ValueError):
            self.wire()

    def test_invalid_phase_refused(self):
        self.rows[0]["phase"] = "unknown"
        with self.assertRaises(ValueError):
            self.wire()

    def test_invalid_unit_refused(self):
        self.rows[0]["unit"] = "seconds"
        with self.assertRaises(ValueError):
            self.wire()

    def test_invalid_numeric_values_refused(self):
        for value in (
            True, "850", -1, 0,
            float("nan"), float("inf"), 86400001
        ):
            with self.subTest(value=value):
                self.rows[0]["value"] = value
                with self.assertRaises(ValueError):
                    self.wire()

    def test_unverified_measurement_refused(self):
        self.rows[0]["measurement_verified"] = False
        with self.assertRaises(ValueError):
            self.wire()

    def test_causality_claim_refused(self):
        self.rows[0]["causality_established"] = True
        with self.assertRaises(ValueError):
            self.wire()

    def test_missing_field_refused(self):
        del self.rows[0]["unit"]
        with self.assertRaises(ValueError):
            self.wire()

    def test_omitted_evidence_refused(self):
        self.context["candidates"][0][
            "e36_evidence_availability"
        ][0]["status"] = "OMITTED"

        with self.assertRaises(ValueError):
            self.wire()


if __name__ == "__main__":
    unittest.main(verbosity=2)
