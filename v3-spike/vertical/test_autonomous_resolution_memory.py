import unittest
import sqlite3
import tempfile
from pathlib import Path
from copy import deepcopy
from autonomous_resolution_memory import remember,load
from enterprise_context import digest

class MemoryTest(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path=Path(d.name)/"memory.sqlite"
        self.plan={"run_id":"RUN-"+"A"*16,"review_id":"AI-"+"a"*32,"state":"PROPOSED","production_authorized":False}
        run=self.plan["run_id"]
        ph=digest(self.plan)
        self.action={"classification":"SYNTHETIC_LAB_AUTONOMOUS_ACTION_RECEIPT","status":"SIMULATED",
            "executed_on_host":False,"production_authorized":False,"operational_decision":"DENY",
            "admission_id":"LAB-"+"b"*32,"admission_sha256":"b"*64,"receipt_id":"ACT-"+"c"*32,
            "consumed_at":"2026-01-01T10:00:00+00:00","binding":{"run_id":run,"workflow_id":run,
                "incident_id":"INC-CI-INGEST-"+"d"*32,"plan_sha256":ph,"lab_action":{"resource":"NODE-CI-ROOT"}}}
        ah=digest(self.action)
        self.review={"review_id":self.plan["review_id"],"plan_sha256":ph,"production_authorized":False}
        self.policy={"classification":"V3_LAB_POLICY_ADMISSION_READBACK","result":"PASS","admission_count":1,
            "admission_id":self.action["admission_id"],"admission_sha256":self.action["admission_sha256"],
            "consumed_at":self.action["consumed_at"],"run_id":run,"plan_sha256":ph,"action_receipt_sha256":ah,
            "production_authorized":False,"operational_decision":"DENY"}
        self.verify={"classification":"SYNTHETIC_LAB_VERIFY","status":"RECOVERED","original_run_id":run,
            "comparison_run_id":"RUN-"+"B"*16,"action_receipt_id":self.action["receipt_id"],"action_receipt_sha256":ah,
            "causality_established":False,"production_authorized":False,"operational_decision":"DENY",
            "measurements":{"within_baseline_tolerance":True},
            "original_evidence":[{"evidence_id":"E1","payload_hash":"a"*64}],
            "comparison_evidence":[{"evidence_id":"E2","payload_hash":"b"*64}]}
        self.report={"classification":"V3_E17_AUTONOMOUS_CAMPAIGN","result":"PASS","hitl_receipts":0,"worker_submissions":1,
            "production_authorized":False,"operational_decision":"DENY","workflow_id":run,"action_receipt":deepcopy(self.action),
            "action_receipt_sha256":ah,"review":{"plan":self.plan},"review_readback":deepcopy(self.review),
            "verification":deepcopy(self.verify)}
    def connect(self):return sqlite3.connect(self.path)
    def save(self):return remember(self,self.report,worker=self.action,verification=self.verify,policy=self.policy,review=self.review)
    def test_persist_idempotent(self):
        record=self.save()
        self.assertEqual(self.save(),record)
        self.assertEqual(load(self,record["case_id"]),record)
        self.assertIs(record["observed_evidence"],False)
        self.assertIs(record["causality_established"],False)
    def test_reject_rehashed_embedded_id_on_repeat(self):
        import json
        from autonomous_resolution_memory import catalog_for_run
        record = self.save()
        original = record["case_id"]
        record["case_id"] = "LEARN-" + "f"*64
        with self.connect() as db:
            db.execute("UPDATE measured_resolution_memory SET payload=?,payload_hash=? WHERE case_id=?",
                       (json.dumps(record), digest(record), original))
        with self.assertRaises(ValueError):
            self.save()
        with self.assertRaises(ValueError):
            load(self, original)
        with self.assertRaises(ValueError):
            catalog_for_run(self, record["source_run_id"])

    def test_reject_hitl(self):
        self.report["hitl_receipts"]=1
        with self.assertRaises(ValueError):self.save()
    def test_reject_changed_readback(self):
        self.policy["admission_sha256"]="0"*64
        with self.assertRaises(ValueError):self.save()
    def test_reject_not_recovered(self):
        self.verify["status"]="NOT_RECOVERED"
        self.report["verification"]=deepcopy(self.verify)
        with self.assertRaises(ValueError):self.save()
    def test_corrupt_storage(self):
        record=self.save()
        with self.connect() as db:db.execute("UPDATE measured_resolution_memory SET payload_hash=?",("0"*64,))
        with self.assertRaises(ValueError):load(self,record["case_id"])
    def test_scoped_catalog_and_no_initialization(self):
        from autonomous_resolution_memory import catalog_for_run
        rid=self.plan["run_id"]
        self.assertEqual(catalog_for_run(self,rid)["state"],"NO_LOCAL_REFERENCE")
        with self.connect() as db:
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='measured_resolution_memory'").fetchone())
        case=self.save()
        for selected in (rid,self.verify["comparison_run_id"]):
            result=catalog_for_run(self,selected)
            self.assertEqual(result["state"],"REFERENCES_ONLY")
            self.assertEqual(result["cases"],[{"case":case,"case_sha256":digest(case)}])
        self.assertEqual(catalog_for_run(self,"RUN-"+"C"*16)["cases"],[])
        with self.assertRaises(ValueError):catalog_for_run(self,"bad")
    def test_catalog_corruption(self):
        from autonomous_resolution_memory import catalog_for_run
        self.save()
        with self.connect() as db:db.execute("UPDATE measured_resolution_memory SET payload_hash=?",("0"*64,))
        with self.assertRaises(ValueError):catalog_for_run(self,self.plan["run_id"])
if __name__=="__main__":unittest.main()
