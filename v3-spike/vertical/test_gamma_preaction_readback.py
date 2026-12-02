"""E32 GAMMA historical readback, no provider or live target required."""
import json
import tempfile
import threading
import unittest
from contextlib import closing
from copy import deepcopy
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from ai_invocation_ledger import InvocationLedger
from enterprise_clock import EnterpriseClock
from dependency_preaction import PreactionOwner
from lab_service_dependency_fixtures import DependencyFixture
from test_dependency_preaction_review import A, C, fake
from test_dependency_preaction_evidence import context
from test_dependency_verify_readback import RID
from http_demo import server

class GammaPreactionReadbackTests(unittest.TestCase):
    def episode(self, ledger):
        store={}
        with DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
            owner=PreactionOwner(target)
            target.inject()
            receipt=owner.observe()
            def publish(rows):
                store["context"]=context(rows)
                return RID
            def load(_):
                return deepcopy(store["context"])
            with patch("dependency_preaction_review.call", side_effect=fake):
                saved=ledger.execute_preaction(owner,receipt,publish,load,A,C)
        return saved, load

    def test_missing_table_does_not_initialize_ledger(self):
        with tempfile.TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            with self.assertRaises(KeyError):
                InvocationLedger.preaction_snapshot(clock,lambda _:None,RID)
            with closing(clock.connect()) as db:
                self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='ai_preaction_reviews'").fetchone())

    def test_by_run_readback_and_integrity(self):
        with tempfile.TemporaryDirectory() as root:
            ledger=InvocationLedger(root)
            saved,load=self.episode(ledger)
            clock=EnterpriseClock(root)
            with patch("dependency_preaction_review.call",side_effect=AssertionError("unexpected inference")):
                restored=InvocationLedger.preaction_snapshot(clock,load,RID)
                self.assertEqual(restored,InvocationLedger.preaction_snapshot(clock,load,RID,saved["review_id"]))
                self.assertEqual(restored["receipt_sha256"],saved["receipt_sha256"])
                self.assertTrue(restored["historical_only"])
                for key in ("inference_performed","live_freshness_attested","action_authorized","production_authorized"):
                    self.assertIs(restored[key],False)
                self.assertEqual(len(restored["binding"]["bindings"]),3)
                for rid in ("RUN-"+"F"*16,"invalid"):
                    with self.assertRaises((ValueError,KeyError)):
                        InvocationLedger.preaction_snapshot(clock,load,rid)
                with self.assertRaises(KeyError):
                    InvocationLedger.preaction_snapshot(clock,load,RID,"PAI-"+"0"*32)
                bad=load(RID)
                bad[1]["evidence"][0]["payload_hash"]="0"*64
                with self.assertRaises(ValueError):
                    InvocationLedger.preaction_snapshot(clock,lambda _:bad,RID)
                with closing(clock.connect()) as db,db:
                    db.execute("UPDATE ai_preaction_reviews SET payload_hash=?",("0"*64,))
                with self.assertRaises(ValueError):
                    InvocationLedger.preaction_snapshot(clock,load,RID)

    def test_existing_http_boundary_without_ai_configuration(self):
        with tempfile.TemporaryDirectory() as root:
            ledger=InvocationLedger(root)
            saved,load=self.episode(ledger)
            clock=EnterpriseClock(root)
            with patch("http_demo.dynamic_context",side_effect=lambda *a,**kw:load(a[2])), \
                 patch("dependency_preaction_review.call",side_effect=AssertionError("unexpected inference")), \
                 server(core_config=(18110,"fixture-token",RID),
                        context_config=(18111,18112,"NODE-CI-ROOT","INC-CI-CONTEXT"),
                        enterprise_clock=clock) as http:
                self.assertIsNone(http.ai_runtime)
                thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
                base="http://127.0.0.1:%d"%http.server_port
                def post(payload,origin=base,host=None):
                    headers={"Origin":origin,"Content-Type":"application/json"}
                    if host:headers["Host"]=host
                    req=Request(base+"/api/v1/dependency/preaction-readback",
                                data=json.dumps(payload).encode(),headers=headers)
                    with urlopen(req,timeout=5) as r:return json.load(r)
                try:
                    d=post({"run_id":RID})
                    self.assertEqual(d["review_id"],saved["review_id"])
                    self.assertEqual(d,post({"run_id":RID,"review_id":saved["review_id"]}))
                    self.assertFalse(d["inference_performed"])
                    self.assertFalse(d["action_authorized"])
                    for bad in ({"run_id":RID,"action_authorized":True},
                                {"run_id":"RUN-"+"F"*16},
                                {"run_id":RID,"review_id":"PAI-"+"0"*32}):
                        with self.assertRaises(HTTPError):post(bad)
                    with self.assertRaises(HTTPError):post({"run_id":RID},"http://foreign.invalid")
                    with self.assertRaises(HTTPError):post({"run_id":RID},host="foreign.invalid")
                    with closing(clock.connect()) as db:
                        self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_preaction_reviews").fetchone()[0],1)
                finally:
                    http.shutdown();thread.join(5)

if __name__=="__main__":
    unittest.main()
