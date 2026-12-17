import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime,timezone,timedelta
from pathlib import Path
from unittest.mock import patch
from test_lab_autonomy import admission,R,A
from policy.lab_admission_journal import AdmissionJournal

class JournalTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"policy.sqlite3"
        self.plan=admission()
        self.enabled=True
        self.journal=self.reopen()
    def connect(self):return sqlite3.connect(self.path,timeout=5)
    def reopen(self):
        return AdmissionJournal(self.connect,lambda _:deepcopy(self.plan),lambda:self.enabled)
    def issue(self):return self.journal.issue(R)
    def consume(self,grant,journal=None,workflow=A):
        return (journal or self.journal).consume(**grant,workflow_id=workflow)
    def test_issue_consume_and_restart(self):
        grant=self.issue()
        proof=self.consume(grant,self.reopen())
        self.assertEqual(proof["execution_status"],"NOT_EXECUTED")
        self.assertIs(proof["production_authorized"],False)
        self.assertEqual(self.reopen().read(grant["admission_id"])["consumed_at"],proof["consumed_at"])
        with self.assertRaises(ValueError):self.consume(grant,self.reopen())
        with self.assertRaises(ValueError):self.reopen().issue(R)
    def test_wrong_hash_and_workflow(self):
        grant=self.issue()
        with self.assertRaises(ValueError):self.consume(dict(grant,admission_sha256="0"*64))
        with self.assertRaises(ValueError):self.consume(grant,workflow="RUN-"+"C"*16)
        self.assertIsNone(self.journal.read(grant["admission_id"])["consumed_at"])
    def test_changed_context(self):
        from policy.lab_autonomy import digest
        grant=self.issue()
        self.plan["plan"]["lab_action"]["target_id"]="e"*32
        self.plan["plan_sha256"]=digest(self.plan["plan"])
        with self.assertRaises(ValueError):self.consume(grant)
    def test_disabled_and_expired(self):
        self.enabled=False
        with self.assertRaises(ValueError):self.issue()
        self.enabled=True
        grant=self.issue()
        self.enabled=False
        with self.assertRaises(ValueError):self.consume(grant)
        self.enabled=True
        with patch("policy.lab_admission_journal.datetime") as clock:
            clock.now.return_value=datetime.now(timezone.utc)+timedelta(seconds=61)
            clock.fromisoformat.side_effect=datetime.fromisoformat
            with self.assertRaises(ValueError):self.consume(grant)
    def test_concurrent_consume(self):
        grant=self.issue()
        def attempt(_):
            try:self.consume(grant,self.reopen());return True
            except ValueError:return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(attempt,range(8))),1)
    def test_corrupt_storage(self):
        grant=self.issue()
        with self.connect() as db:db.execute("UPDATE lab_admissions SET payload_hash=?",("0"*64,))
        with self.assertRaises(ValueError):self.consume(grant)
    def _target(self):
        from lab_target_fence import LabTargetFence
        from policy.lab_autonomy import digest
        p=self.plan["plan"]
        fence=LabTargetFence(run_id=p["run_id"],incident_id=p["incident_id"],
                            resource=p["lab_action"]["resource"],context_sha256=p["target_context_sha256"])
        p["lab_action"]=fence.scope()
        self.plan["plan_sha256"]=digest(p)
        return fence

    def _claim(self,fence,grant,consume=None):
        return fence.claim_autonomous(grant["admission_id"],grant["admission_sha256"],R,
                      self.plan["plan_sha256"],consume or self.journal.consume)

    def test_real_journal_target_claim_and_shared_fence(self):
        from policy.lab_autonomy import digest
        fence=self._target()
        grant=self.issue()
        proof=self._claim(fence,grant)
        self.assertEqual(proof["status"],"CLAIMED_NO_EXECUTION")
        self.assertIs(proof["action_authorized"],False)
        self.assertIsNotNone(self.journal.read(grant["admission_id"])["consumed_at"])
        self.assertEqual(self._claim(fence,grant)["status"],"UNKNOWN_BLOCKED")
        binding=fence._binding | {"receipt_id":"HITL-"+"a"*32,"receipt_sha256":"b"*64}
        record={"classification":"SYNTHETIC_LAB_RESERVATION","binding":binding,
                "operational_decision":"DENY","executed_on_host":False,
                "production_authorized":False,"action_authorized":False}
        self.assertEqual(fence.claim(dict(record,reservation_sha256=digest(record),
                    disposition="RESERVED_NO_EXECUTION"))["status"],"UNKNOWN_BLOCKED")

    def test_ambiguous_policy_call_blocks_target(self):
        from unittest.mock import Mock
        fence=self._target()
        grant=self.issue()
        call=Mock(side_effect=TimeoutError())
        with self.assertRaises(TimeoutError):self._claim(fence,grant,call)
        self.assertEqual(self._claim(fence,grant,call)["status"],"UNKNOWN_BLOCKED")
        call.assert_called_once()

    def test_wrong_incarnation_consumption_cannot_claim(self):
        from lab_target_fence import LabTargetFence
        fence=self._target()
        grant=self.issue()
        p=self.plan["plan"]
        replacement=LabTargetFence(run_id=p["run_id"],incident_id=p["incident_id"],
                       resource=p["lab_action"]["resource"],context_sha256=p["target_context_sha256"])
        with self.assertRaises(ValueError):self._claim(replacement,grant)
        self.assertEqual(self._claim(replacement,grant)["status"],"UNKNOWN_BLOCKED")
        with self.assertRaises(ValueError):self._claim(fence,grant)

if __name__=="__main__":unittest.main()
