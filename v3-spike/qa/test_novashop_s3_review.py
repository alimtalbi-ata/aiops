"""Fixture-only E34 producer tests; no model or Docker execution."""
import copy
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from test_novashop_s3_preaction import PreactionTests
from novashop_s3_preaction import prepare
from novashop_s3_admission import LiveS3Owner
from novashop_s3_review import ReviewJournal
from policy.lab_autonomy import digest
class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.args=PreactionTests().fixture()
        first=True
        def probe():
            nonlocal first
            a=copy.deepcopy(self.args);now=int(time.time())-(3 if first else 0)
            first=False
            for row in a[2:4]:row.update(observed_at=now,oldest_sample_at=now-1)
            return prepare(*a,now=now)
        self.owner=LiveS3Owner(probe)
        self.journal=ReviewJournal(lambda:sqlite3.connect(Path(self.temp.name)/"review.db"))
        self.providers=({"model":"fixture-a","endpoint":"http://127.0.0.1:18001/v1/chat/completions"},{"model":"fixture-c","endpoint":"http://127.0.0.1:18002/v1/chat/completions"})
    def loader(self,original,fresh):
        run={"run_id":"RUN-1234567890ABCDEF","incident_id":"INC-CI-INGEST-"+"b"*32,"mode":"DEMO","status":"CREATED","scenario_id":"CI-INGEST"}
        baseline={"target":self.args[0],"s3":dict(original["s3"],value=1,triggered=False)}
        obs={"BASELINE":baseline,"FAULT":original,"REFRESH":fresh}
        refs=[{"evidence_id":f"EVD-{i:016X}","run_id":run["run_id"],"incident_id":run["incident_id"],"observation_role":role,
               "payload_hash":digest({"run_id":run["run_id"],"incident_id":run["incident_id"],"observation_role":role,"observation":obs[role]})}
              for i,role in enumerate(obs,1)]
        return {"run":run,"evidence":refs,"observations":obs}
    def test_persist_and_no_replay(self):
        def fake(role,provider,payload,timeout,domain):
            self.assertEqual(domain,"NOVASHOP_PREACTION_V2")
            return {"candidate_id":"C001","evidence_ids":["O001","O002","O003"],"verdict":"SELECT_CANDIDATE" if role=="ANALYST" else "AGREE_CANDIDATE"},{
                "role":role,"model":provider["model"],"prompt_version":"E34_V2","status":"RECEIVED"}
        with patch("novashop_s3_review.call",side_effect=fake) as calls,patch("novashop_s3_review.validate_receipt",side_effect=lambda x:x):
            result=self.journal.execute(self.owner,self.loader,*self.providers)
            self.assertEqual(result["review"]["state"],"OBSERVATION_SUPPORTED")
            self.assertTrue(result["review"]["receipt_persisted"])
            self.assertFalse(result["review"]["action_authorized"])
            with self.assertRaises(ValueError):self.journal.execute(self.owner,self.loader,*self.providers)
            self.assertEqual(calls.call_count,2)
    def test_critic_http_error_persisted_without_replay(self):
        from test_dual_model_advisory import provider
        from ai_invocation_ledger import validate_receipt
        with provider("fixture-a","ANALYST") as (a,ar), provider("fixture-c","CRITIC",http_status=500) as (c,cr):
            result=self.journal.execute(self.owner,self.loader,a,c)
            receipt=result["review"]
            self.assertEqual(receipt["state"],"UNKNOWN")
            self.assertEqual(receipt["operational_decision"],"DENY")
            self.assertTrue(receipt["receipt_persisted"])
            self.assertFalse(receipt["action_authorized"])
            self.assertFalse(receipt["production_authorized"])
            self.assertIsNone(receipt["critic"])
            self.assertEqual(len(receipt["invocations"]),2)
            inv=receipt["invocations"][1]
            self.assertEqual(validate_receipt(inv),inv)
            self.assertEqual(inv["diagnostic_code"],"HTTP_ERROR")
            self.assertEqual(inv["http_status"],500)
            self.assertEqual(inv["retry_count"],0)
            with self.assertRaises(ValueError):
                self.journal.execute(self.owner,self.loader,a,c)
            self.assertEqual((len(ar),len(cr)),(1,1))

    def test_reserve_prevents_second_call(self):
        def fake(role,provider,payload,timeout,domain):
            return {"candidate_id":"C001","evidence_ids":["O001","O002","O003"],"verdict":"SELECT_CANDIDATE"},{
                "role":role,"model":provider["model"],"prompt_version":"E34_V2","status":"RECEIVED"}
        with patch("novashop_s3_review.model_budget",side_effect=[10,0]),patch("novashop_s3_review.call",side_effect=fake) as calls,patch("novashop_s3_review.validate_receipt",side_effect=lambda x:x):
            result=self.journal.execute(self.owner,self.loader,*self.providers)
            self.assertEqual(result["review"]["state"],"UNKNOWN")
            self.assertIsNone(result["review"]["critic"])
            self.assertTrue(result["review"]["receipt_persisted"])
            calls.assert_called_once()
    def test_measured_e34_timing(self):
        # UTC query and minimum sample timestamps from LAB archive 16688213181.
        # This checks chronology alone; the late sample cannot revive an expired review.
        from novashop_s3_admission import independent_pair
        def pair(at,oldest):
            return {k:dict(observed_at=at,oldest_sample_at=oldest) for k in ("s3","postgres")}
        old=pair(1797184163,1797184160.745)
        self.assertFalse(independent_pair(old,pair(1797184164,1797184160.745)))
        self.assertFalse(independent_pair(old,pair(1797184164,1797184163)))
        with self.assertRaises(ValueError):independent_pair(old,pair(1797184164,1797184165))
        with self.assertRaises(ValueError):independent_pair(old,pair(1797184164,1797184159))
        self.assertTrue(independent_pair(old,pair(1797184295,1797184290.745)))

    def test_waits_until_both_dependencies_advance(self):
        from novashop_s3_review import confirm
        start=self.owner.deadline()
        old=self.owner.original()
        valid=self.owner.refresh()
        partial=copy.deepcopy(valid)
        partial["postgres"]=copy.deepcopy(old["postgres"])
        partial["observation_sha256"]=digest({k:v for k,v in partial.items() if k!="observation_sha256"})
        with patch.object(self.owner,"_probe",side_effect=[old,partial,valid]),patch("novashop_s3_review.time.sleep") as pause:
            self.assertEqual(confirm(self.owner),valid)
            self.assertEqual(pause.call_count,2)
            self.assertEqual(self.owner.deadline(),start)

    def test_frozen_scrape_exits_before_publication(self):
        from unittest.mock import Mock
        publish=Mock()
        start=self.owner.deadline()-60_000_000_000
        with patch.object(self.owner,"refresh",return_value=self.owner.original()), \
             patch("novashop_s3_review.time.monotonic_ns",side_effect=[start,start,start,start,start+10_000_000_000]), \
             patch("novashop_s3_review.time.sleep"),patch("novashop_s3_review.call") as calls:
            with self.assertRaisesRegex(ValueError,"No independent"):
                self.journal.execute(self.owner,publish,*self.providers)
            publish.assert_not_called()
            calls.assert_not_called()

    def test_foreign_payload_rejected(self):
        def altered(o,f):
            x=self.loader(o,f);x["evidence"][0]["payload_hash"]="a"*64;return x
        with patch("novashop_s3_review.call") as calls:
            with self.assertRaises(ValueError):self.journal.execute(self.owner,altered,*self.providers)
            calls.assert_not_called()
if __name__=="__main__":unittest.main()
