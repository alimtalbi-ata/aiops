"""Targeted E33 journal checks; fixture authorization is not real HITL."""
import sqlite3,tempfile,time,unittest
from copy import deepcopy
from pathlib import Path
from policy.lab_admission_journal import N8nEnterpriseAdmissionJournal
from policy.lab_autonomy import digest

class N8nJournalTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"policy.sqlite3"
        self.enabled=True
        self.approved=True
        self.p={"classification":"N8N_ENTERPRISE_PROXY_PRIVATE_PREFLIGHT_ONLY",
            "profile":"ENTERPRISE_DISPOSABLE_PROXY_LAB_V1","run_id":"RUN-"+"A"*16,
            "incident_id":"INC-N8N-LAB-VCENTER_API_DOWN-DEMO1",
            "target_id":"a"*32,"owner_id":"b"*32,"incident_type":"VCENTER_API_DOWN",
            "lab_action":{"action":"RESTORE_LAB_HTTP_MANAGEMENT_PROXY","resource":"NODE-CI-ENT-ESXI-PAR","target_id":"a"*32},
            "review_record_sha256":"1"*64,"evidence_record_sha256":"2"*64,
            "binding_sha256":"3"*64,"observation_sha256":"4"*64,
            "deadline_monotonic_ns":time.monotonic_ns()+50*10**9,
            "max_attempts":0,"action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
        self.rid="N8N-"+digest([self.p["run_id"],self.p["review_record_sha256"]])[:32]
        self.auth={"classification":"VERIFIED_N8N_LAB_AUTHORIZATION_ONLY","review_id":self.rid,
            "run_id":self.p["run_id"],"plan_sha256":digest(self.p),
            "decision":"APPROVED_LAB_ONLY","production_authorized":False}
        self.auth["authorization_sha256"]=digest(self.auth)
    def reopen(self):
        return N8nEnterpriseAdmissionJournal(lambda:sqlite3.connect(self.path),
            lambda _:deepcopy(self.p),lambda:self.enabled,
            lambda _:deepcopy(self.auth) if self.approved else None)
    def test_issue_consume_once_after_reopen(self):
        grant=self.reopen().issue(self.rid)
        result=self.reopen().consume(**grant,workflow_id=self.p["run_id"])
        self.assertEqual(result["execution_status"],"NOT_EXECUTED")
        self.assertIs(result["production_authorized"],False)
        with self.assertRaises(ValueError):self.reopen().consume(**grant,workflow_id=self.p["run_id"])
        with self.assertRaises(ValueError):self.reopen().issue(self.rid)
    def test_referral_is_not_approval(self):
        self.approved=False
        with self.assertRaises(ValueError):self.reopen().issue(self.rid)
    def test_changed_evidence_blocks_consumption(self):
        grant=self.reopen().issue(self.rid)
        self.p["evidence_record_sha256"]="9"*64
        with self.assertRaises(ValueError):self.reopen().consume(**grant,workflow_id=self.p["run_id"])
        self.assertIsNone(self.reopen().read(grant["admission_id"])["consumed_at"])
    def test_expired_or_revoked(self):
        grant=self.reopen().issue(self.rid)
        self.approved=False
        with self.assertRaises(ValueError):self.reopen().consume(**grant,workflow_id=self.p["run_id"])
        self.approved=True
        self.p["deadline_monotonic_ns"]=time.monotonic_ns()-1
        with self.assertRaises(ValueError):self.reopen().consume(**grant,workflow_id=self.p["run_id"])

if __name__=="__main__":unittest.main()
