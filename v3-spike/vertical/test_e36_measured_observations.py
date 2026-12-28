import unittest

from unittest.mock import patch

import test_e36_technical_observations as fixture

from e36_technical_observations import extract


class E36MeasuredObservationTests(unittest.TestCase):

    def setUp(self):
        self.fixture = fixture.E36TechnicalObservationTests()
        self.fixture.setUp()

        self.samples = [
            840.0, 850.0, 850.5, 860.0, 900.0
        ]

        self.enterprise = {
            "measurement": {
                "samples_ms": self.samples
            }
        }

        self.fixture.payload["signal"]["enterprise"] = (
            self.enterprise
        )

    def extract(self):
        return extract(
            self.fixture.build(),
            self.fixture.reference
        )

    def test_existing_normalizer_reused(self):
        with patch(
            "e36_technical_observations.normalize",
            return_value=self.enterprise
        ) as normalize:
            result = self.extract()

        normalize.assert_called_once_with(
            self.enterprise, "metric"
        )

        self.assertTrue(result["measurement_verified"])
        self.assertEqual(result["value"], 850.5)

    def test_median_mismatch_refused(self):
        self.fixture.payload["signal"][
            "observation"
        ]["value"] = 100

        with patch(
            "e36_technical_observations.normalize",
            return_value=self.enterprise
        ):
            with self.assertRaisesRegex(
                ValueError, "measured median mismatch"
            ):
                self.extract()

    def test_normalizer_failure_propagates(self):
        with patch(
            "e36_technical_observations.normalize",
            side_effect=ValueError("invalid measurement")
        ):
            with self.assertRaisesRegex(
                ValueError, "invalid measurement"
            ):
                self.extract()

    def test_samples_not_exported(self):
        with patch(
            "e36_technical_observations.normalize",
            return_value=self.enterprise
        ):
            result = self.extract()

        self.assertNotIn("samples_ms", str(result))
        self.assertNotIn("enterprise", result)

    def test_reported_only_not_measurement_verified(self):
        self.fixture.payload["signal"]["enterprise"] = {}

        result = self.extract()

        self.assertFalse(result["measurement_verified"])

    def test_invalid_enterprise_refused(self):
        self.fixture.payload["signal"]["enterprise"] = []

        with self.assertRaises(ValueError):
            self.extract()


if __name__ == "__main__":
    unittest.main(verbosity=2)
