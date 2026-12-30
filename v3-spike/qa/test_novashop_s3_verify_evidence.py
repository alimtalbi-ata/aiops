"""Reuse existing Verify fixture, only test comparison publication/readback."""
import copy
import os
import unittest
from unittest.mock import patch
from test_novashop_s3_verify import VerifyTests
from novashop_s3_verify_evidence import ComparisonPublisher,comparison_signal
from policy.lab_autonomy import digest
from ingestion_demo import ingest
class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.f=VerifyTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.v=self.f.verify()
        inc=ingest(comparison_signal(self.v))["incidents"][0]
        self.run={"run_id":"RUN-ABCDEF0123456789","incident_id":"INC-CI-INGEST-"+digest(inc)[:32],"mode":"DEMO","scenario_id":"CI-INGEST","status":"CREATED"}
        self.core={"run":self.run,"policy":"DENY","production_authorized":False}
        self.rows=[]
        with patch.dict(os.environ,{"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted"}):
            self.publisher=ComparisonPublisher(self.f.v,self.f.j,self.f.f.connect,18081,"x"*32,18082,lambda:copy.deepcopy(self.f.original))
        def post(port,body):
            r={"evidence_id":"EVD-FFFFFFFFFFFFFFFF","payload_hash":digest(body["payload"])}
            self.rows.append(copy.deepcopy({**body,**r}));return r
        for name,kwargs in [
            ("create_run",{"return_value":{"core":self.core}}),
            ("read_run",{"side_effect":lambda *a,**k:copy.deepcopy(self.core)}),
            ("get_ingestion_evidence",{"side_effect":lambda *a:{"items":copy.deepcopy(self.rows)}}),
            ("post_legacy_evidence_json",{"side_effect":post})]:
            p=patch("novashop_s3_verify_evidence."+name,**kwargs);p.start();self.addCleanup(p.stop)
    def test_exact_comparison_and_no_duplicate(self):
        result=self.publisher.publish(self.f.aid)
        self.assertNotEqual(result["comparison_run"]["run_id"],result["original_run_id"])
        self.assertEqual(self.publisher.read(self.f.aid),result)
        self.assertFalse(result["learn_eligible"])
        with self.assertRaises(ValueError):self.publisher.publish(self.f.aid)
        self.assertEqual(len(self.rows),1)
        self.rows[0]["payload"]["verification"]["status"]="NOT_RECOVERED"
        with self.assertRaises(ValueError):self.publisher.read(self.f.aid)
    def test_original_run_rejected(self):
        self.core["run"]["run_id"]=self.v["run_id"]
        with self.assertRaises(ValueError):self.publisher.publish(self.f.aid)
        self.assertEqual(self.rows,[])
if __name__=="__main__":unittest.main()
