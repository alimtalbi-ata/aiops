import unittest

from observed_source_presentation import project_observed_source_status


class SourcePresentationTests(unittest.TestCase):
    def setUp(self):
        self.readback = {
            "schema": "aiops.demo.enterprise-source-only-readback.v1",
            "tenant_id": "observed-ci",
            "core_run_id": "RUN-ABCDEF0123456789",
            "matched_count": 3,
            "write_attempts": 0,
            "source_packet_bytes_verified": True,
            "full_provenance_envelope_verified": False,
            "authenticated_server_readback_qualified": False,
            "gamma_readback_qualified": False,
            "production_authorized": False,
        }
        self.observations = [
            {"phase": phase, "external_id": "packet-" + str(i),
             "source_sha256": str(i) * 64}
            for i, phase in enumerate(("BASELINE", "DEGRADED", "RESTORED"), 1)
        ]

    def test_only_source_bytes_are_qualified(self):
        result = project_observed_source_status(self.readback, self.observations)
        self.assertEqual(len(result["observations"]), 3)
        self.assertTrue(result["source_packet_bytes_verified"])
        for flag in ("canonical_incident_admitted", "diagnostic_ai_qualified",
                     "action_executed", "gamma_readback_qualified",
                     "full_provenance_envelope_verified", "production_authorized"):
            self.assertIs(result[flag], False)

    def test_forged_gamma_qualification_is_rejected(self):
        self.readback["gamma_readback_qualified"] = True
        with self.assertRaises(ValueError):
            project_observed_source_status(self.readback, self.observations)

    def test_partial_readback_is_rejected(self):
        self.readback["matched_count"] = 2
        with self.assertRaises(ValueError):
            project_observed_source_status(self.readback, self.observations)

    def test_duplicate_identity_is_rejected(self):
        self.observations[2]["external_id"] = self.observations[0]["external_id"]
        with self.assertRaises(ValueError):
            project_observed_source_status(self.readback, self.observations)


if __name__ == "__main__":
    unittest.main()
