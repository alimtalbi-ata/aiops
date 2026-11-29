import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from ai_invocation_ledger import InvocationLedger,validate_receipt
from test_dual_model_advisory import provider,change
from test_historical_analyst_critic import HistoricalAnalystCriticTest

class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.root=tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.ledger=InvocationLedger(self.root.name)
        self.history=HistoricalAnalystCriticTest().history()
    def execute(self,am=None,cm=None):
        with provider("fixture-a","ANALYST",am) as (a,ar),provider("fixture-c","CRITIC",cm) as (c,cr):
            return self.ledger.execute(self.history,a,c),ar,cr
    def test_completed_and_rejected_persist_after_restart_and_backup(self):
        ok,_,_=self.execute()
        fail,_,cr=self.execute(am=lambda p,r:change(p,r,evidence_ids=["invented"]))
        self.assertEqual(cr,[])
        ids=[ok["review_id"],fail["review_id"]]
        reopened=InvocationLedger(self.root.name)
        good=reopened.read(ids[0])
        self.assertEqual(good["receipt_sha256"],ok["receipt_sha256"])
        self.assertEqual(reopened.read(ids[1])["record"]["invocations"][0]["status"],"REJECTED")
        self.assertNotIn("invented",json.dumps(reopened.read(ids[1])))
        self.assertNotIn("messages",json.dumps(good))
        s=reopened.summary(ids)
        self.assertEqual(s["invocations"],3)
        self.assertEqual(s["groups"][0]["total_tokens"],30)
        with tempfile.TemporaryDirectory() as restored:
            copy=InvocationLedger(restored)
            with closing(reopened.clock.connect()) as src,closing(copy.clock.connect()) as dest:src.backup(dest)
            self.assertEqual(copy.summary(ids),s)
            self.assertEqual(copy.read(ids[0]),good)
    def test_partial_usage_is_not_total(self):
        a,_,_=self.execute()
        b,_,_=self.execute(am=lambda p,r:p.pop("usage"))
        groups=self.ledger.summary([a["review_id"],b["review_id"]])["groups"]
        self.assertEqual(groups[0]["usage_reported_count"],1)
        self.assertIsNone(groups[0]["total_tokens"])
        self.assertEqual(groups[0]["reported_partial_total_tokens"],15)
        self.assertIsNone(groups[0]["cost"])
    def test_out_of_bounds_usage_persists_without_fabricated_tokens(self):
        def oversized(payload, result):
            payload["usage"]={"prompt_tokens":10**9,"completion_tokens":1,"total_tokens":10**9+1}
        out, ar, cr = self.execute(am=oversized)
        self.assertEqual((len(ar),len(cr)),(1,1))
        saved=InvocationLedger(self.root.name).read(out["review_id"])
        self.assertEqual(saved["receipt_sha256"],out["receipt_sha256"])
        analyst,critic=saved["record"]["invocations"]
        self.assertEqual(analyst["status"],"VALIDATED")
        self.assertEqual(analyst["usage_source"],"unavailable")
        for field in ("prompt_tokens","completion_tokens","total_tokens","cost","ttft_ms"):
            self.assertIsNone(analyst[field])
        self.assertEqual(critic["total_tokens"],15)
        self.assertEqual(saved["record"]["state"],"CANDIDATE_ONLY")

    def test_usage_boundary_matches_ledger(self):
        from dual_model_advisory import usage
        out,_,_=self.execute()
        template=self.ledger.read(out["review_id"])["record"]["invocations"][0]
        for p,c,total,expected in ((0,0,0,"provider_reported"),
            (10**9,0,10**9,"provider_reported"),
            (10**9,1,10**9+1,"unavailable"),
            (True,0,1,"unavailable"),(-1,1,0,"unavailable"),
            (1,2,4,"unavailable")):
            with self.subTest(p=p,c=c,total=total):
                counters=usage({"usage":{"prompt_tokens":p,"completion_tokens":c,"total_tokens":total}})
                self.assertEqual(counters["usage_source"],expected)
                validate_receipt(dict(template,**counters))

    def test_tampering_and_missing_id_fail(self):
        a,_,_=self.execute()
        ident=a["review_id"]
        with self.assertRaises(KeyError):self.ledger.read("AI-"+"0"*32)
        with closing(self.ledger.clock.connect()) as db,db:
            db.execute("UPDATE ai_invocation_reviews SET payload_hash=? WHERE review_id=?",("0"*64,ident))
        with self.assertRaises(ValueError):self.ledger.read(ident)
        with self.assertRaises(ValueError):self.ledger.summary([ident])
    def test_capacity_prevents_calls(self):
        with patch("ai_invocation_ledger.MAX_RECORDS",0),patch("ai_invocation_ledger.review") as call:
            with self.assertRaises(ValueError):self.ledger.execute(self.history,{}, {})
            call.assert_not_called()
    def test_invalid_receipts_rejected(self):
        a,_,_=self.execute()
        r=self.ledger.read(a["review_id"])["record"]["invocations"][0]
        for fields in ({"raw_prompt":"secret"},{"cost":1},{"total_tokens":99},{"latency_ms":float("nan")},{"provider_identity_attested":True}):
            with self.assertRaises(ValueError):validate_receipt(dict(r,**fields))

    def test_decision_handoff_persists_with_bound_evidence(self):
        out,_,_=self.execute()
        saved=InvocationLedger(self.root.name).read_decision(out["review_id"])
        decision=saved["decision"]
        self.assertEqual(decision["state"],"CANDIDATE_ONLY")
        self.assertEqual(decision["receipt_sha256"],out["receipt_sha256"])
        self.assertEqual(decision["analyst"]["candidate_id"],decision["critic"]["candidate_id"])
        self.assertEqual(set(decision["analyst"]["evidence_ids"]),{r["evidence_id"] for r in decision["observed_evidence"]})
        self.assertTrue(all(r["run_id"] in decision["run_ids"] and len(r["payload_hash"])==64 for r in decision["observed_evidence"]))
        self.assertIs(decision["action_authorized"],False)
        self.assertEqual(decision["operational_decision"],"DENY")
        with tempfile.TemporaryDirectory() as restored:
            copy=InvocationLedger(restored)
            with closing(self.ledger.clock.connect()) as src,closing(copy.clock.connect()) as dst:src.backup(dst)
            self.assertEqual(copy.read_decision(out["review_id"]),saved)

    def test_rejected_review_has_no_action_authority(self):
        out,_,_=self.execute(am=lambda p,r:change(p,r,evidence_ids=["invented"]))
        decision=self.ledger.read_decision(out["review_id"])["decision"]
        self.assertEqual(decision["state"],"UNKNOWN")
        self.assertIsNone(decision["analyst"])
        self.assertEqual(decision["observed_evidence"],[])
        self.assertIs(decision["action_authorized"],False)

    def test_decision_tamper_and_missing_fail_closed(self):
        out,_,_=self.execute()
        ident=out["review_id"]
        with closing(self.ledger.clock.connect()) as db,db:
            db.execute("UPDATE ai_decision_handoffs SET payload_hash=? WHERE review_id=?",("0"*64,ident))
        with self.assertRaises(ValueError):self.ledger.read_decision(ident)
        with closing(self.ledger.clock.connect()) as db,db:
            db.execute("DELETE FROM ai_decision_handoffs WHERE review_id=?",(ident,))
        with self.assertRaises(KeyError):self.ledger.read_decision(ident)
        self.assertEqual(self.ledger.read(ident)["receipt_sha256"],out["receipt_sha256"])

if __name__=="__main__":unittest.main()
