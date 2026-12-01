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

    def test_receipt_and_evidence_types_are_not_interchangeable(self):
        from copy import deepcopy
        for kind, (nominal, fault) in CapacityDetector.PROBES.items():
            d=CapacityDetector(kind,'a'*32)
            for i,phase,probe in ((0,'baseline',nominal),(1,'baseline',nominal),
                                  (2,'fault',fault),(3,'fault',fault)):
                proof=d.observe(self.sample(d,i,phase,probe))
            b,f=proof['baseline_windows'][-1],proof['fault_windows'][-1]
            self.assertEqual(validate_capacity_detection(proof,b,f),proof)
            for field,value in (('observation_count',4.0),('action_authorized',0),
                                ('production_authorized',0.0)):
                with self.subTest(kind=kind,field=field),self.assertRaises(ValueError):
                    validate_capacity_detection({**proof,field:value},b,f)
            for original,which in ((b,'baseline'),(f,'fault')):
                for field,value in original['m'].items():
                    changed=deepcopy(original)
                    changed['m'][field]=int(value) if type(value) is bool else float(value)
                    with self.subTest(kind=kind,phase=which,field=field),self.assertRaises(ValueError):
                        validate_capacity_detection(proof,changed if which=='baseline' else b,
                                                    changed if which=='fault' else f)

    def test_persisted_first_windows_and_distinct_run(self):
        import json
        from copy import deepcopy
        from periodic_incident_detector import verify_capacity_detection_witness
        for kind, (nominal, fault) in CapacityDetector.PROBES.items():
            d=CapacityDetector(kind,'a'*32)
            for i,phase,probe in ((0,'baseline',nominal),(1,'baseline',nominal),
                                  (2,'fault',fault),(3,'fault',fault)):
                proof=d.observe(self.sample(d,i,phase,probe))
            rid="RUN-"+"A"*16
            original="RUN-"+"B"*16
            iid="INC-CI-INGEST-"+"c"*32
            refs=[{"evidence_id":"EVD-"+c*16,"payload_hash":c.lower()*64} for c in ("A","B")]
            rows=[dict(ref,signal={"source":"event:lab-capacity-detection-witness",
                    "enterprise":{"message":json.dumps(window)}})
                  for ref,window in zip(refs,(proof["baseline_windows"][0],proof["fault_windows"][0]))]
            core={"run":{"run_id":rid,"incident_id":iid,"mode":"DEMO"},"production_authorized":False}
            context={"run_id":rid,"root":"LAB","production_authorized":False,"evidence":refs,"verified_signals":rows}
            witness={"run_id":rid,"incident_id":iid,"evidence":refs}
            check=lambda p,w,ctx:verify_capacity_detection_witness(p,w,lambda _: (core,ctx),original,"LAB")
            self.assertEqual(check(proof,witness,context),witness)
            with self.assertRaises(ValueError):check(proof,dict(witness,run_id=original),context)
            for altered in (dict(context,root="OTHER"),dict(context,verified_signals=rows[:1])):
                with self.assertRaises(ValueError):check(proof,witness,altered)
            changed=deepcopy(context)
            changed["verified_signals"][0]["signal"]["enterprise"]["message"]=json.dumps(proof["baseline_windows"][1])
            with self.assertRaises(ValueError):check(proof,witness,changed)
            changed=deepcopy(proof)
            changed["fault_windows"][0]["at"]=proof["fault_windows"][1]["at"]
            with self.assertRaises(ValueError):check(changed,witness,context)

# Separate suite uses the same measured-window fixture helper.
class RollingPollingTest(unittest.TestCase):
    sample=CapacityDetectorTest.sample
    def test_long_nominal_polling_yields_exact_four_window_receipt(self):
        from periodic_incident_detector import RollingCapacityDetector
        for kind,(nominal,fault) in CapacityDetector.PROBES.items():
            with self.subTest(kind=kind):
                d=RollingCapacityDetector(kind,"a"*32)
                for i in range(20):
                    self.assertIsNone(d.observe(self.sample(d,i,"baseline",nominal)))
                self.assertEqual(d.state,"ARMED")
                self.assertIsNone(d.observe(self.sample(d,20,"fault",fault)))
                proof=d.observe(self.sample(d,21,"fault",fault))
                self.assertEqual(d.polls,22)
                self.assertEqual(proof["observation_count"],4)
                self.assertEqual(proof["baseline_windows"][0],self.sample(d,18,"baseline",nominal))
                self.assertEqual(validate_capacity_detection(proof,self.sample(d,19,"baseline",nominal),self.sample(d,21,"fault",fault)),proof)
                with self.assertRaises(ValueError):d.observe(self.sample(d,22,"fault",fault))

    def test_gap_requires_new_commissioning_and_targets_are_independent(self):
        from periodic_incident_detector import RollingCapacityDetector
        detectors=[RollingCapacityDetector(k,str(i+1)*32) for i,k in enumerate(CapacityDetector.PROBES)]
        for d in detectors:
            n,f=CapacityDetector.PROBES[d.kind]
            d.observe(self.sample(d,0,"baseline",n))
            d.observe(self.sample(d,1,"baseline",n))
            d.observe(self.sample(d,2,"fault",f))
        detectors[0].observe(None)
        for i,d in enumerate(detectors):
            n,f=CapacityDetector.PROBES[d.kind]
            proof=d.observe(self.sample(d,3,"fault",f))
            if i==0:
                self.assertIsNone(proof)
                self.assertEqual(d.state,"COMMISSIONING")
                d.observe(self.sample(d,4,"baseline",n))
                d.observe(self.sample(d,5,"baseline",n))
                d.observe(self.sample(d,6,"fault",f))
                proof=d.observe(self.sample(d,7,"fault",f))
            self.assertEqual(proof["target_id"],d.target_id)
            self.assertEqual(proof["observation_count"],4)

    def test_replay_foreign_target_and_budget_fail_closed(self):
        from periodic_incident_detector import RollingCapacityDetector
        n,f=CapacityDetector.PROBES["CPU_SATURATION"]
        for change in (lambda w:w,lambda w:{**w,"t":"b"*32}):
            d=RollingCapacityDetector("CPU_SATURATION","a"*32)
            w=self.sample(d,0,"baseline",n)
            d.observe(w)
            with self.assertRaises(ValueError):d.observe(change(w))
            self.assertEqual(d.state,"BLOCKED")
            with self.assertRaises(ValueError):d.observe(self.sample(d,1,"baseline",n))
        d=RollingCapacityDetector("CPU_SATURATION","a"*32,max_polls=4)
        for i in range(4):d.observe(None)
        with self.assertRaises(ValueError):d.observe(None)

class DurablePollingTest(unittest.TestCase):
    sample=CapacityDetectorTest.sample
    def test_reopen_and_gap_recommission_all_families(self):
        import sqlite3,tempfile
        from pathlib import Path
        from periodic_incident_detector import DurableCapacityDetector
        for i,(kind,(nominal,fault)) in enumerate(CapacityDetector.PROBES.items(),1):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"poll.db"
                class Clock:
                    def connect(self):return sqlite3.connect(path)
                d=DurableCapacityDetector(Clock(),kind,str(i)*32)
                d.register()
                d.observe(self.sample(d,0,"baseline",nominal))
                d.observe(self.sample(d,1,"baseline",nominal))
                d.observe(self.sample(d,2,"fault",fault))
                reopened=DurableCapacityDetector(Clock(),kind,d.target_id)
                self.assertEqual(d.read(),reopened.read())
                reopened.interrupt()
                self.assertIsNone(reopened.observe(self.sample(d,3,"fault",fault)))
                self.assertEqual(reopened.state,"COMMISSIONING")
                for j in (4,5):reopened.observe(self.sample(d,j,"baseline",nominal))
                reopened.observe(self.sample(d,6,"fault",fault))
                proof=reopened.observe(self.sample(d,7,"fault",fault))
                final=DurableCapacityDetector(Clock(),kind,d.target_id).read()
                self.assertEqual(final["detection"],proof)
                self.assertEqual(final["poll_count"],9)
                self.assertEqual(final["state"],"DETECTED")
                with self.assertRaises(ValueError):reopened.observe(None)
                with self.assertRaises(sqlite3.IntegrityError):reopened.register()
                with Clock().connect() as db:
                    db.execute("UPDATE capacity_poll_transcript SET payload_hash=?",("0"*64,))
                with self.assertRaises(ValueError):reopened.read()

    def test_elapsed_gap_and_foreign_poll_block(self):
        import sqlite3,tempfile
        from pathlib import Path
        from periodic_incident_detector import DurableCapacityDetector
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"poll.db"
            class Clock:
                def connect(self):return sqlite3.connect(path)
            d=DurableCapacityDetector(Clock(),"CPU_SATURATION","a"*32)
            n,f=CapacityDetector.PROBES[d.kind]
            d.register()
            d.observe(self.sample(d,0,"baseline",n))
            d.observe(self.sample(d,1,"baseline",n))
            self.assertIsNone(d.observe(self.sample(d,10,"fault",f)))
            self.assertEqual(d.state,"COMMISSIONING")
            with self.assertRaises(ValueError):d.observe({**self.sample(d,11,"baseline",n),"t":"b"*32})
            reopened=DurableCapacityDetector(Clock(),d.kind,d.target_id)
            self.assertEqual(reopened.state,"BLOCKED")
            with self.assertRaises(ValueError):reopened.observe(None)

if __name__=='__main__':unittest.main()
