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
    def test_single_readback_rejects_extra_admission(self):
        with closing(self.connect()) as db,db:
            db.execute("INSERT INTO lab_admissions SELECT ?,?,?,?,payload,payload_hash,consumed_at FROM lab_admissions",
                       ("LAB-"+"f"*32,"AI-"+"e"*32,"RUN-"+"E"*16,"e"*32))
        with self.assertRaises(ValueError):self.verify()
if __name__=="__main__":unittest.main()
