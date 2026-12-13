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
        def probe():
            a=copy.deepcopy(self.args);now=int(time.time())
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
    def test_rag_is_context_only_and_versioned(self):
        snapshot=self.loader(self.owner.original(),self.owner.refresh())
        def history(s,read):
            return {"classification":"NOVASHOP_LIVE_RAG_HISTORICAL_REFERENCE","current_run_id":s["run"]["run_id"],
                    "snapshot_sha256":digest(s),"current_evidence_ids":sorted(e["evidence_id"] for e in s["evidence"]),
                    "reference":{"excerpt":"Prior measured LAB recovery only","observed_evidence":False},
                    "historical_measurements":{"outcome":"RECOVERED","s3_up_after":1},
                    "observed_evidence":False,"action_authorized":False,"production_authorized":False}
        payloads={}
        def fake(role,provider,payload,timeout,domain):
            self.assertEqual(domain,"NOVASHOP_PREACTION_V4")
            self.assertEqual(payload["historical_reference"],{"alias":"H001","s3_up_after":1,"observed_evidence":False})
            self.assertEqual(payload["candidates"][0]["evidence_ids"],["O001","O002","O003"])
            payloads[role]=digest(payload)
            return {"candidate_id":"C001","evidence_ids":["O001","O002","O003"],"verdict":"SELECT_CANDIDATE" if role=="ANALYST" else "AGREE_CANDIDATE"},{
                "role":role,"model":provider["model"],"prompt_version":"E34_V4","status":"RECEIVED"}
        with patch("novashop_s3_review.call",side_effect=fake),patch("novashop_s3_review.validate_receipt",side_effect=lambda x:x):
            result=self.journal.execute(self.owner,self.loader,*self.providers,read_exact=lambda:snapshot,historical_reader=history)
        self.assertEqual(result["review"]["model_context_sha256"],payloads)
        self.assertEqual(result["review"]["state"],"OBSERVATION_SUPPORTED")
        self.assertFalse(result["review"]["action_authorized"])
        self.assertNotIn("H001",result["review"]["analyst"]["evidence_ids"])
    def test_foreign_payload_rejected(self):
        def altered(o,f):
            x=self.loader(o,f);x["evidence"][0]["payload_hash"]="a"*64;return x
        with patch("novashop_s3_review.call") as calls:
            with self.assertRaises(ValueError):self.journal.execute(self.owner,altered,*self.providers)
            calls.assert_not_called()
if __name__=="__main__":unittest.main()
