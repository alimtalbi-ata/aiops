import unittest

import test_e36_technical_observations as fixture

from e36_technical_observations import extract


class E36EnterpriseContractTests(unittest.TestCase):

    def setUp(self):
        self.fixture = fixture.E36TechnicalObservationTests()
        self.fixture.setUp()

        self.signal = self.fixture.payload["signal"]

        self.enterprise = {
            "occurred_at": "2026-12-28T12:00:00Z",
            "asset_id": "NODE-CI-ENT-ASSET-PAR",
            "application_id": "NODE-CI-ENT-APP-PAY",
            "measurement": {
                "classification": "MEASURED_SYNTHETIC_LAB",
                "method": "HTTP_MONOTONIC_MEDIAN_5",
                "samples_ms": [
                    840.0, 850.0, 850.5, 860.0, 900.0
                ]
            }
        }

        self.signal["enterprise"] = self.enterprise

    def extract(self):
        return extract(
            self.fixture.build(),
            self.fixture.reference
        )

    def test_real_enterprise_normalizer(self):
        result = self.extract()
        self.assertTrue(result["measurement_verified"])
        self.assertEqual(result["value"], 850.5)

    def test_real_median_mismatch(self):
        self.signal["observation"]["value"] = 100
        with self.assertRaises(ValueError):
            self.extract()

    def test_invalid_sample_count(self):
        self.enterprise["measurement"]["samples_ms"].pop()
        with self.assertRaises(ValueError):
            self.extract()

    def test_invalid_measurement_method(self):
        self.enterprise["measurement"]["method"] = "UNKNOWN"
        with self.assertRaises(ValueError):
            self.extract()

    def test_invalid_measurement_classification(self):
        self.enterprise["measurement"][
            "classification"
        ] = "PRODUCTION"
        with self.assertRaises(ValueError):
            self.extract()

    def test_invalid_asset_scope(self):
        self.enterprise["asset_id"] = "FOREIGN-ASSET"
        with self.assertRaises(ValueError):
            self.extract()

    def test_invalid_timestamp(self):
        self.enterprise["occurred_at"] = "invalid"
        with self.assertRaises(ValueError):
            self.extract()

    def test_free_text_in_metric_refused(self):
        self.enterprise["message"] = "UNTRUSTED"
        with self.assertRaises(ValueError):
            self.extract()

    def test_zero_latency_refused(self):
        self.signal["observation"]["value"] = 0
        with self.assertRaises(ValueError):
            self.extract()

    def test_no_samples_exported(self):
        result = self.extract()
        self.assertNotIn("samples_ms", str(result))
        self.assertNotIn("asset_id", result)
        self.assertFalse(result["causality_established"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
