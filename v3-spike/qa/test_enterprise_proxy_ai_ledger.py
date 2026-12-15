"""Existing SQLite ledger persistence and read-only replay; model transport fixture."""
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from ai_invocation_ledger import InvocationLedger,digest
from lab_enterprise_component_proxies import campaign,digest as proxy_digest
from test_enterprise_proxy_ai_review import context,fake,A,C,RID


class ProxyLedgerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx=context(campaign("NETWORK_PACKET_LOSS",recover=True))
        cls.other=context(campaign("NETWORK_PACKET_LOSS",recover=False))

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ledger=InvocationLedger(self.temp.name)

    def reader(self,_):
        return deepcopy(self.ctx)

    def execute(self):
        with patch("enterprise_proxy_ai_review.call",side_effect=fake) as calls:
            result=self.ledger.execute_enterprise_proxy(self.reader,RID,A,C)
        self.assertEqual(calls.call_count,2)
        return result

    def test_persistence_restart_and_idempotency(self):
        first=self.execute()
        self.assertTrue(first["receipt_persisted"])
        reopened=InvocationLedger(self.temp.name)
        with patch("enterprise_proxy_ai_review.call") as calls:
            self.assertEqual(reopened.read_enterprise_proxy(first["review_id"],self.reader,RID),first)
            self.assertEqual(reopened.execute_enterprise_proxy(self.reader,RID,A,C),first)
        calls.assert_not_called()

    def test_scope_and_provider_change_no_inference(self):
        first=self.execute()
        with patch("enterprise_proxy_ai_review.call") as calls:
            with self.assertRaises(KeyError):
                self.ledger.read_enterprise_proxy(first["review_id"],self.reader,"RUN-0000000000000002")
            with self.assertRaises(ValueError):
                self.ledger.read_enterprise_proxy(first["review_id"],lambda _:deepcopy(self.other),RID)
            with self.assertRaises(ValueError):
                self.ledger.execute_enterprise_proxy(self.reader,RID,dict(A,model="different"),C)
            with self.assertRaises(ValueError):
                self.ledger.execute_enterprise_proxy(lambda _:deepcopy(self.other),RID,A,C)
        calls.assert_not_called()

    def test_rehashed_authority_and_citation_tamper(self):
        first=self.execute()
        with closing(self.ledger.clock.connect()) as db:
            raw,sha=db.execute("SELECT payload,payload_hash FROM ai_enterprise_proxy_reviews").fetchone()
        for mutation in ("authority","citations","state","prompt","extra"):
            record=json.loads(raw); out=record["assessment"]
            if mutation=="authority":out["action_authorized"]=True
            elif mutation=="citations":out["analyst"]["evidence_ids"][-1]="EVD-"+"F"*16
            elif mutation=="state":out["state"]="DISPUTED"
            elif mutation=="prompt":out["invocations"][0]["prompt_version"]="E31_V1"
            else:out["unexpected"]=True
            out["review_sha256"]=proxy_digest({k:v for k,v in out.items() if k!="review_sha256"})
            with closing(self.ledger.clock.connect()) as db,db:
                db.execute("UPDATE ai_enterprise_proxy_reviews SET payload=?,payload_hash=?",
                           (json.dumps(record,sort_keys=True),digest(record)))
            with patch("enterprise_proxy_ai_review.call") as calls,self.assertRaises(ValueError):
                self.ledger.read_enterprise_proxy(first["review_id"],self.reader,RID)
            calls.assert_not_called()
        with closing(self.ledger.clock.connect()) as db,db:
            db.execute("UPDATE ai_enterprise_proxy_reviews SET payload=?,payload_hash=?",(raw,sha))
        self.assertEqual(self.ledger.read_enterprise_proxy(first["review_id"],self.reader,RID),first)

    def test_abstention_persisted_without_retry(self):
        def abstain(*args,**kwargs):
            _,r=fake(*args,**kwargs)
            return {"candidate_id":None,"evidence_ids":[],"verdict":"ABSTAIN"},r
        with patch("enterprise_proxy_ai_review.call",side_effect=abstain) as calls:
            first=self.ledger.execute_enterprise_proxy(self.reader,RID,A,C)
        self.assertEqual(calls.call_count,1)
        self.assertEqual(first["assessment"]["state"],"UNKNOWN")
        with patch("enterprise_proxy_ai_review.call") as calls:
            self.assertEqual(self.ledger.execute_enterprise_proxy(self.reader,RID,A,C),first)
        calls.assert_not_called()


if __name__=="__main__":
    unittest.main()
