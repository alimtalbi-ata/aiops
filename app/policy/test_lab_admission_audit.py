import sqlite3
import unittest
from contextlib import closing
from copy import deepcopy
from policy.lab_admission_journal import AdmissionJournal
from policy.lab_admission_audit import verify_persisted_admission
from policy.lab_autonomy import digest
from test_lab_autonomy import admission,R,A
import tempfile
from pathlib import Path

class AdmissionAuditTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/"journal.sqlite3"
        self.plan=admission()
        journal=AdmissionJournal(self.connect,lambda _:deepcopy(self.plan),lambda:True)
        grant=journal.issue(R)
        used=journal.consume(**grant,workflow_id=A)
        action=dict(grant,classification="SYNTHETIC_LAB_AUTONOMOUS_ACTION_RECEIPT",
            status="SIMULATED",executed_on_host=False,production_authorized=False,
            operational_decision="DENY",binding=used["binding"],consumed_at=used["consumed_at"])
        self.report=dict(classification="V3_E17_AUTONOMOUS_CAMPAIGN",result="PASS",
            worker_submissions=1,hitl_receipts=0,production_authorized=False,operational_decision="DENY",
            workflow_id=A,action_receipt=action,action_receipt_sha256=digest(action),
            review={"review_id":R,"plan":self.plan["plan"],"plan_sha256":self.plan["plan_sha256"]},
            verification={"original_run_id":A,"action_receipt_sha256":digest(action),"status":"RECOVERED"})
    def connect(self):return sqlite3.connect(self.path)
    def verify(self):
        with closing(self.connect()) as db:return verify_persisted_admission(db,self.report)
    def test_persisted_readback(self):
        self.assertEqual(self.verify()["result"],"PASS")
        self.assertEqual(self.verify()["admission_count"],1)
    def test_changed_plan(self):
        self.report["review"]["plan"]["max_attempts"]=2
        with self.assertRaises(ValueError):self.verify()
    def test_missing_consumption(self):
        with closing(self.connect()) as db,db:db.execute("UPDATE lab_admissions SET consumed_at=NULL")
        with self.assertRaises(ValueError):self.verify()
    def test_hitl_not_autonomous(self):
        self.report["hitl_receipts"]=1
        with self.assertRaises(ValueError):self.verify()
    def test_wrong_verify(self):
        self.report["verification"]["status"]="NOT_RECOVERED"
        with self.assertRaises(ValueError):self.verify()
    def test_pair_rejects_repeated_episode(self):
        from policy.lab_admission_audit import verify_pair
        r=deepcopy(self.report)
        r["application_probe"]={"run_id":"RUN-"+"C"*16,"service_run_id":A,"evidence":[{"evidence_id":"probe"}]}
        r["verification"].update(comparison_run_id="RUN-"+"D"*16,
            original_evidence=[{"evidence_id":"original"}],comparison_evidence=[{"evidence_id":"comparison"}])
        r["action_receipt"]["receipt_id"]="ACT-"+"a"*32
        with closing(self.connect()) as db:
            with self.assertRaises(ValueError):verify_pair(db,[r,r])
    def test_readback_three_episodes_after_restore(self):
        from policy.lab_admission_audit import verify_pair, verify_triplet

        def add_episode(index):
            source=admission()
            plan=source["plan"]
            review_id=f"AI-{index:032x}"
            run_id=f"RUN-{index+32:016X}"
            incident_id=f"INC-CI-INGEST-{index:032x}"
            plan.update(review_id=review_id,run_id=run_id,incident_id=incident_id)
            plan["lab_action"]["target_id"]=f"{index:032x}"
            plan["observed_evidence"][0].update(run_id=run_id,incident_id=incident_id)
            source.update(review_id=review_id,plan_sha256=digest(plan))
            journal=AdmissionJournal(self.connect,lambda _:source,lambda:True)
            grant=journal.issue(review_id)
            used=journal.consume(**grant,workflow_id=run_id)
            action=dict(self.report["action_receipt"],**grant)
            action.update(binding=used["binding"],consumed_at=used["consumed_at"])
            return dict(self.report,workflow_id=run_id,action_receipt=action,
                        action_receipt_sha256=digest(action),
                        review={"review_id":review_id,"plan":plan,"plan_sha256":digest(plan)},
                        verification={"original_run_id":run_id,"action_receipt_sha256":digest(action),
                                      "status":"RECOVERED"})

        episodes=[self.report,add_episode(2)]
        for index,episode in enumerate(episodes,1):
            self._add_episode_identities(episode,index)
        with closing(self.connect()) as db:
            pair=verify_pair(db,episodes)
        negative=add_episode(3)
        self._add_episode_identities(negative,3)
        negative["verification"].update(status="NOT_RECOVERED",measurements={"within_baseline_tolerance":False})
        episodes.append(negative)
        restored=self.path.with_name("restored.sqlite3")
        with closing(self.connect()) as db,closing(sqlite3.connect(restored)) as backup:
            db.backup(backup)
        before=restored.read_bytes()
        with closing(sqlite3.connect(f"{restored.as_uri()}?mode=ro",uri=True)) as db:
            result=verify_triplet(db,episodes)
            self.assertEqual(result["episodes"][:2],pair["episodes"])
            self.assertEqual((result["admission_count"],result["distinct_runs"],result["distinct_evidence"]),(3,9,33))
            with self.assertRaises(ValueError):
                verify_triplet(db,[episodes[2],episodes[0],episodes[1]])
            with self.assertRaises(ValueError):
                verify_triplet(db,[episodes[0],episodes[0],episodes[2]])
            negative["verification"]["measurements"]["within_baseline_tolerance"]=True
            with self.assertRaises(ValueError):
                verify_triplet(db,episodes)
        self.assertEqual(restored.read_bytes(),before)

    @staticmethod
    def _add_episode_identities(episode,index):
        def evidence(start,count):
            return [{"evidence_id":f"EVD-{start+offset:016X}"} for offset in range(count)]

        episode["action_receipt"]["receipt_id"]=f"ACT-{index:032x}"
        episode["action_receipt_sha256"]=digest(episode["action_receipt"])
        episode["verification"].update(comparison_run_id=f"RUN-{index+64:016X}",
            original_evidence=evidence(100*index,4),comparison_evidence=evidence(100*index+4,6),
            action_receipt_sha256=episode["action_receipt_sha256"])
        episode["application_probe"]={"run_id":f"RUN-{index+96:016X}",
            "service_run_id":episode["workflow_id"],"evidence":evidence(100*index+10,1)}

    def test_single_readback_rejects_extra_admission(self):
        with closing(self.connect()) as db,db:
            db.execute("INSERT INTO lab_admissions SELECT ?,?,?,?,payload,payload_hash,consumed_at FROM lab_admissions",
                       ("LAB-"+"f"*32,"AI-"+"e"*32,"RUN-"+"E"*16,"e"*32))
        with self.assertRaises(ValueError):self.verify()
if __name__=="__main__":unittest.main()
