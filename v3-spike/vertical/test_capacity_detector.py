import unittest
from datetime import datetime, timezone, timedelta
from periodic_incident_detector import CapacityDetector, validate_capacity_detection

class CapacityDetectorTest(unittest.TestCase):
    def sample(self, d, i, phase, probe):
        return {'p':phase, 't':d.target_id, 'm':dict(probe),
                'at':(datetime(2026,1,1,tzinfo=timezone.utc)+timedelta(seconds=i)).isoformat()}

    def test_all_three_families_require_four_measured_windows(self):
        for kind, (nominal, fault) in CapacityDetector.PROBES.items():
            with self.subTest(kind=kind):
                d=CapacityDetector(kind,'a'*32)
                for i,phase,probe in ((0,'baseline',nominal),(1,'baseline',nominal),(2,'fault',fault)):
                    self.assertIsNone(d.observe(self.sample(d,i,phase,probe)))
                result=d.observe(self.sample(d,3,'fault',fault))
                self.assertEqual(result['state'],'DETECTED')
                self.assertEqual(len(result['baseline_windows']),2)
                self.assertEqual(len(result['fault_windows']),2)
                self.assertIs(result['action_authorized'],False)
                self.assertEqual(validate_capacity_detection(result,result['baseline_windows'][-1],result['fault_windows'][-1]),result)
                with self.assertRaises(ValueError):d.observe(self.sample(d,4,'fault',fault))

    def test_unavailable_and_unknown_break_streak(self):
        d=CapacityDetector('DISK_CAPACITY','a'*32); nominal,fault=d.PROBES[d.kind]
        d.observe(self.sample(d,0,'baseline',nominal));d.observe(None)
        d.observe(self.sample(d,1,'baseline',nominal));self.assertEqual(d.state,'COMMISSIONING')
        d.observe(self.sample(d,2,'baseline',nominal));d.observe(self.sample(d,3,'fault',fault))
        self.assertIsNone(d.observe(self.sample(d,4,'fault',{'used_bytes':1})))
        self.assertIsNone(d.observe(self.sample(d,5,'fault',fault)))
        self.assertEqual(d.observe(self.sample(d,6,'fault',fault))['state'],'DETECTED')

    def test_no_trust_in_phase_label_or_numeric_bool(self):
        d=CapacityDetector('CPU_SATURATION','a'*32)
        for i in range(3):self.assertIsNone(d.observe(self.sample(d,i,'baseline',{'load_process_active':0})))
        self.assertEqual(d.state,'COMMISSIONING')
        self.assertIsNone(d.observe(self.sample(d,3,'baseline',{'load_process_active':True})))
        self.assertEqual(d.state,'COMMISSIONING')

    def test_wrong_incarnation_and_replay(self):
        d=CapacityDetector('CPU_SATURATION','a'*32);nominal,_=d.PROBES[d.kind]
        w=self.sample(d,0,'baseline',nominal)
        with self.assertRaises(ValueError):d.observe({**w,'t':'b'*32})
        d.observe(w)
        with self.assertRaises(ValueError):d.observe(w)

    def test_unknown_family_and_budget(self):
        with self.assertRaises(ValueError):CapacityDetector('UNKNOWN','a'*32)
        d=CapacityDetector('CPU_SATURATION','a'*32)
        for _ in range(100):self.assertIsNone(d.observe(None))
        with self.assertRaises(ValueError):d.observe(None)

    def test_receipt_mutation_or_unbound_evidence(self):
        from copy import deepcopy
        d=CapacityDetector('CPU_SATURATION','a'*32);nominal,fault=d.PROBES[d.kind]
        for i,phase,probe in ((0,'baseline',nominal),(1,'baseline',nominal),(2,'fault',fault),(3,'fault',fault)):
            result=d.observe(self.sample(d,i,phase,probe))
        b,f=result['baseline_windows'][-1],result['fault_windows'][-1]
        for bad in ({**result,'action_authorized':True},{**result,'target_id':'b'*32},
                    {**result,'observation_count':5}):
            with self.assertRaises(ValueError):validate_capacity_detection(bad,b,f)
        bad=deepcopy(result);bad['fault_windows'][0]['m']['load_process_active']=False
        with self.assertRaises(ValueError):validate_capacity_detection(bad,b,f)
        with self.assertRaises(ValueError):validate_capacity_detection(result,b,{**f,'at':b['at']})

if __name__=='__main__':unittest.main()
