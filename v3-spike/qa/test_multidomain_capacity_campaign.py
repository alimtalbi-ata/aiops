import unittest
from multidomain_capacity_campaign import campaign, validate

class CapacityCampaignTests(unittest.TestCase):
    def test_all_mixed_outcomes(self):
        report = campaign()
        self.assertEqual((report["patterns"], report["component_runs"]), (8, 24))
        self.assertEqual((report["recovered"], report["not_recovered"]), (12, 12))
        self.assertEqual(len({tuple(s["pattern"]) for s in report["scenarios"]}), 8)
        self.assertEqual(report["product_core_evidence"], "NOT_RUN")
        self.assertEqual(report["policy_worker"], "NOT_RUN")
        self.assertFalse(report["production_authorized"])

    def test_false_positive_and_authority_rejected(self):
        r = {"incident_type":"CPU_SATURATION", "classification":"LAB_BOUNDED_PROCESS_PROXY",
             "baseline":{"load_process_active":False}, "incident":{"load_process_active":True},
             "after":{"load_process_active":True}, "cpu_saturation_attested":False,
             "production_authorized":False, "worker_executions":0, "verdict":"NOT_RECOVERED"}
        self.assertEqual(validate(r["incident_type"], r["classification"], False, r), "NOT_RECOVERED")
        for mutation in ({"verdict":"RECOVERED"}, {"production_authorized":True},
                         {"worker_executions":1}, {"cpu_saturation_attested":True}):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate(r["incident_type"], r["classification"], False, dict(r, **mutation))

if __name__ == "__main__":
    unittest.main()
