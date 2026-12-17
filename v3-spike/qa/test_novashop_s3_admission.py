"""Only synthetic Policy contract tests; never call Docker or models."""
import copy
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from test_novashop_s3_preaction import PreactionTests
from novashop_s3_preaction import prepare
from novashop_s3_admission import LiveS3Owner,NovaShopAdmissionJournal
from policy.lab_autonomy import digest

class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.args=PreactionTests().fixture()
        self.enabled=True
        first=True
        def probe():
            nonlocal first
            args=copy.deepcopy(self.args);now=int(time.time())-(3 if first else 0)
            first=False
            for row in args[2:4]:row.update(observed_at=now,oldest_sample_at=now-1)
            return prepare(*args,now=now)
        self.owner=LiveS3Owner(probe)
        self.rid="NSP-"+"a"*32
        run={"run_id":"RUN-1234567890ABCDEF","incident_id":"INC-CI-INGEST-"+"b"*32,
             "scenario_id":"CI-INGEST","mode":"DEMO","status":"CREATED"}
        refs=[{"evidence_id":f"EVD-{i:016X}","payload_hash":str(i)*64,"run_id":run["run_id"],
               "incident_id":run["incident_id"],"observation_role":role} for i,role in enumerate(("BASELINE","FAULT","REFRESH"),1)]
        ids=sorted(e["evidence_id"] for e in refs)
        o=self.owner.original()
        r={"classification":"NOVASHOP_S3_LIVE_PREACTION_REVIEW","review_id":self.rid,"run_id":run["run_id"],"incident_id":run["incident_id"],
           "target":o["target"],"observation_sha256":o["observation_sha256"],"evidence_sha256":digest(refs),
           "state":"OBSERVATION_SUPPORTED","analyst":{"candidate_id":"C001","evidence_ids":ids,"verdict":"SELECT_CANDIDATE"},
           "critic":{"candidate_id":"C001","evidence_ids":ids,"verdict":"AGREE_CANDIDATE"},
           "invocations":[{"role":role,"model":"fixture-"+role,"prompt_version":"E34_V2","status":"VALIDATED","request_count":1,"retry_count":0} for role in ("ANALYST","CRITIC")],
           "receipt_persisted":True,"action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
        r["receipt_sha256"]=digest(r)
        self.snapshot={"run":run,"review":r,"evidence":refs}
        self.connect=lambda:sqlite3.connect(Path(self.temp.name)/"policy.db")
        self.journal=NovaShopAdmissionJournal(self.connect,owner=self.owner,load_verified=lambda _:copy.deepcopy(self.snapshot),enabled=lambda:self.enabled)
    def issue(self):return self.journal.issue(self.rid)
    def consume(self,a):return self.journal.consume(a["admission_id"],a["admission_sha256"],self.snapshot["run"]["run_id"])
    def rehash(self):
        r=self.snapshot["review"];r.pop("receipt_sha256",None);r["receipt_sha256"]=digest(r)
    def test_once(self):
        a=self.issue()
        with self.assertRaises(ValueError):self.issue()
        used=self.consume(a)
        self.assertEqual(used["execution_status"],"NOT_EXECUTED")
        self.assertFalse(used["production_authorized"])
        with self.assertRaises(ValueError):self.consume(a)
    def test_oci_owner_explicit_pin_and_no_refresh_substitution(self):
        pin="127.0.0.1:15080/aiops-v3/nova-s3@sha256:"+"a"*64
        self.args[0]["image"]=self.args[1]["image"]=self.args[5]["image"]=pin
        initial=True
        def probe():
            args=copy.deepcopy(self.args);now=int(time.time())-(3 if initial else 0)
            for row in args[2:4]:row.update(observed_at=now,oldest_sample_at=now-1)
            return prepare(*args,now=now,expected_oci_image=args[0]["image"])
        with self.assertRaises(ValueError):LiveS3Owner(probe)
        owner=LiveS3Owner(probe,expected_oci_image=pin)
        initial=False
        r=self.snapshot["review"];o=owner.original()
        r.update(target=o["target"],observation_sha256=o["observation_sha256"]);self.rehash()
        self.journal=NovaShopAdmissionJournal(self.connect,owner=owner,load_verified=lambda _:copy.deepcopy(self.snapshot),enabled=lambda:True)
        a=self.issue()
        self.assertEqual(self.journal.read(a["admission_id"])["record"]["binding"]["target"]["image"],pin)
        for i in (0,1,5):self.args[i]["image"]=pin[:-1]+"b"
        with self.assertRaises(ValueError):self.consume(a)
        self.assertIsNone(self.journal.read(a["admission_id"])["consumed_at"])
    def test_disabled(self):
        self.enabled=False
        with self.assertRaises(ValueError):self.issue()
    def test_historical_and_disputed(self):
        for key,value in (("classification","NOVASHOP_ARCHIVED_MODEL_ADVISORY"),("state","DISPUTED"),("receipt_persisted",False)):
            before=copy.deepcopy(self.snapshot["review"])
            self.snapshot["review"][key]=value;self.rehash()
            with self.assertRaises(ValueError):self.issue()
            self.snapshot["review"]=before
    def test_service_changed(self):
        a=self.issue();self.args[1]["service_version"]=3;self.args[5]["service_version"]=3
        with self.assertRaises(ValueError):self.consume(a)
        self.assertIsNone(self.journal.read(a["admission_id"])["consumed_at"])
    def test_evidence_changed(self):
        a=self.issue();self.snapshot["evidence"][0]["payload_hash"]="e"*64
        with self.assertRaises(ValueError):self.consume(a)
    def test_frozen_samples_cannot_issue(self):
        with patch.object(self.owner,"_probe",return_value=self.owner.original()):
            with self.assertRaises(ValueError):self.issue()

    def test_stalled_reader_cannot_consume(self):
        grant=self.issue()
        with patch.object(self.owner,"_probe",return_value=self.owner.original()):
            with self.assertRaises(ValueError):self.consume(grant)
        self.assertIsNone(self.journal.read(grant["admission_id"])["consumed_at"])

    def test_expired(self):
        a=self.issue()
        with patch("novashop_s3_admission.time.monotonic_ns",return_value=self.owner._deadline):
            with self.assertRaises(ValueError):self.consume(a)
if __name__=="__main__":unittest.main()
