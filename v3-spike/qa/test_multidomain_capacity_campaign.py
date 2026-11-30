import unittest
from multidomain_capacity_campaign import campaign, validate
from lab_capacity_fixtures import CapacityFixture, SPECS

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

    def test_owner_scoped_lifecycle_and_fresh_probes(self):
        for kind in SPECS:
            with self.subTest(kind=kind):
                with CapacityFixture(kind) as first, CapacityFixture(kind) as second:
                    baseline=first.probe()
                    with self.assertRaises(ValueError):first.restore(target_id=first.target_id,action=first.action)
                    first.inject()
                    fault=first.probe()
                    self.assertNotEqual(baseline,fault)
                    self.assertEqual(second.probe(),baseline)
                    with self.assertRaises(ValueError):first.inject()
                    for kwargs in ({"target_id":second.target_id,"action":first.action},
                                   {"target_id":first.target_id,"action":"UNKNOWN"}):
                        with self.assertRaises(ValueError):first.restore(**kwargs)
                    self.assertEqual(first.probe(),fault)
                    self.assertEqual(first.attempts,0)
                    first.restore(target_id=first.target_id,action=first.action)
                    self.assertEqual(first.probe(),baseline)
                    self.assertEqual(second.probe(),baseline)
                    self.assertEqual(first.attempts,1)
                    with self.assertRaises(ValueError):first.restore(target_id=first.target_id,action=first.action)
                self.assertEqual(first.state,"CLOSED")
                with self.assertRaises(ValueError):first.probe()
                with self.assertRaises(ValueError):first.__enter__()

if __name__ == "__main__":
    unittest.main()
