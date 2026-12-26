"""Focused checks: simulator symptoms are grounded and cannot imply Enterprise effects."""
import copy
import unittest

from test_storage_play_binding import BindingTests
from ontap_path_symptoms import project_ontap_path_symptoms


class OntapPathSymptomsTests(unittest.TestCase):
    def setUp(self):
        fixture = BindingTests(methodName="test_valid_receipt_is_offline_binding_only")
        fixture.setUp()
        self.receipt = fixture.receipt

    def test_validated_three_phase_path_counts(self):
        out = project_ontap_path_symptoms(self.receipt)
        self.assertEqual([o["active_paths"] for o in out["observations"]], [2, 1, 2])
        self.assertEqual([o["redundancy_degraded"] for o in out["observations"]],
                         [False, True, False])
        self.assertTrue(all(o["service_availability_verified"] is False
                            for o in out["observations"]))
        self.assertEqual(out["classification"], "SYNTHETIC_SIMULATOR_TELEMETRY_ONLY")
        for flag in ("business_impact_qualified", "root_cause_qualified",
                     "remediation_executed", "enterprise_readback_qualified",
                     "gamma_integration_qualified", "production_authorized"):
            self.assertIs(out[flag], False)

    def test_rejects_forged_path_signal(self):
        forged = copy.deepcopy(self.receipt)
        forged["phases"][1]["draft"]["evidence_request"]["payload"]["signals"]["active_paths"] = 2
        with self.assertRaises(ValueError):
            project_ontap_path_symptoms(forged)


if __name__ == "__main__":
    unittest.main()
