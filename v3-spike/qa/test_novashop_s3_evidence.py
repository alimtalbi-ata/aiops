"""Fixture contract for exact Core/Evidence publication and readback."""
import copy
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from test_novashop_s3_preaction import PreactionTests
from novashop_s3_preaction import prepare
from novashop_s3_admission import LiveS3Owner
from novashop_s3_evidence import EvidencePublisher
from policy.lab_autonomy import digest
class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        a=PreactionTests().fixture()
        first=True
        def probe():
            nonlocal first
            x=copy.deepcopy(a);now=int(time.time())-(3 if first else 0)
            first=False
            for row in x[2:4]:row.update(observed_at=now,oldest_sample_at=now-1)
            return prepare(*x,now=now)
        self.owner=LiveS3Owner(probe)
        baseline={"target":a[0],"s3":dict(self.owner.original()["s3"],value=1,triggered=False)}
        self.inc={"id":"fixture","evidence":[]}
        self.run={"run_id":"RUN-1234567890ABCDEF","incident_id":"INC-CI-INGEST-"+digest(self.inc)[:32],"mode":"DEMO","scenario_id":"CI-INGEST","status":"CREATED"}
        self.core={"run":self.run,"policy":"DENY","production_authorized":False}
        self.rows=[]
        self.connect=lambda:sqlite3.connect(Path(self.temp.name)/"proof.db")
        with patch.dict(os.environ,{"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted"}):
            self.publisher=EvidencePublisher(self.owner,baseline,self.connect,18081,"x"*32,18082)
        def post(port,body):
            r={"evidence_id":f"EVD-{len(self.rows)+1:016X}","payload_hash":digest(body["payload"])}
            self.rows.append({**body,**r});return r
        for name,kwargs in [
            ("create_run",{"return_value":{"correlation":{"incidents":[self.inc]},"core":self.core}}),
            ("read_run",{"side_effect":lambda *a,**k:copy.deepcopy(self.core)}),
            ("get_ingestion_evidence",{"side_effect":lambda *a:{"items":copy.deepcopy(self.rows)}}),
            ("post_legacy_evidence_json",{"side_effect":post})]:
            p=patch("novashop_s3_evidence."+name,**kwargs);p.start();self.addCleanup(p.stop)
    def test_exact_readback_and_no_replay(self):
        result=self.publisher(self.owner.original(),self.owner.refresh())
        self.assertEqual(len(result["evidence"]),3)
        self.assertEqual(self.publisher.read_exact(),result)
        with self.assertRaises(ValueError):self.publisher(self.owner.original(),self.owner.refresh())
        self.assertEqual(len(self.rows),3)
        self.rows[0]["payload"]["observation"]["s3"]["value"]=0
        with self.assertRaises(ValueError):self.publisher.read_exact()
    def test_same_sample_never_reserved_or_published(self):
        original=self.owner.original()
        with patch("novashop_s3_evidence.create_run") as create:
            with self.assertRaises(ValueError):
                self.publisher(original,original)
            create.assert_not_called()
        self.assertEqual(self.rows,[])
        self.assertEqual(len(self.publisher(original,self.owner.refresh())["evidence"]),3)
    def test_foreign_run(self):
        self.core["run"]["incident_id"]="INC-CI-INGEST-"+"0"*32
        with self.assertRaises(ValueError):self.publisher(self.owner.original(),self.owner.refresh())
        self.assertEqual(self.rows,[])
        with self.assertRaises(ValueError):self.publisher(self.owner.original(),self.owner.refresh())
if __name__=="__main__":unittest.main()
