"""Focused negative-contract tests for installed GAMMA E34 readiness."""
import unittest
from copy import deepcopy
from e34_oci_readiness import assess

RID = "RUN-0123456789ABCDEF"


def sample():
    return {
        "classification": "E34_INDEPENDENT_SAMPLE_LAB", "result": "PASS",
        "production_authorized": False, "operational_decision": "DENY",
        "before": [{"status": 200}] * 3, "after": [{"status": 200}] * 3,
        "snapshot": {
            "run": {"run_id": RID},
            "evidence": [
                {"run_id": RID, "observation_role": role,
                 "evidence_id": "EVD-" + str(i) * 16}
                for i, role in enumerate(("BASELINE", "FAULT", "REFRESH"), 1)
            ],
            "observations": {"FAULT": {
                "s3": {"scenario_id": "NOVASHOP_S3_DOWN", "triggered": True},
                "media": [{"status": 503}] * 3,
            }},
        },
    }


class ReadinessTest(unittest.TestCase):
    def test_valid_readback_is_not_oci_installation_proof(self):
        result = assess(sample(), RID)
        self.assertEqual(result["readiness"], "E34_LIVE_READBACK_VERIFIED")
        self.assertFalse(result["oci_installation_verified"])
        self.assertFalse(result["worker_temporal_verified"])

    def test_foreign_run_rejected(self):
        bad = sample()
        bad["snapshot"]["run"]["run_id"] = "RUN-FFFFFFFFFFFFFFFF"
        with self.assertRaises(ValueError):
            assess(bad, RID)

    def test_duplicate_evidence_rejected(self):
        bad = sample()
        bad["snapshot"]["evidence"][1]["evidence_id"] = bad["snapshot"]["evidence"][0]["evidence_id"]
        with self.assertRaises(ValueError):
            assess(bad, RID)

    def test_missing_fault_rejected(self):
        bad = sample()
        bad["snapshot"]["observations"]["FAULT"]["s3"]["triggered"] = False
        with self.assertRaises(ValueError):
            assess(bad, RID)

    def test_false_media_restoration_rejected(self):
        bad = sample()
        bad["after"][0] = {"status": 503}
        with self.assertRaises(ValueError):
            assess(bad, RID)

    def test_missing_observations_rejected(self):
        bad = sample()
        bad["snapshot"]["observations"] = None
        with self.assertRaises(ValueError):
            assess(bad, RID)

    def test_nonstring_run_rejected(self):
        with self.assertRaises(ValueError):
            assess(sample(), None)

    def test_production_authorization_rejected(self):
        bad = sample()
        bad["production_authorized"] = True
        with self.assertRaises(ValueError):
            assess(bad, RID)


if __name__ == "__main__":
    unittest.main()
