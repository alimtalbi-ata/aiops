"""Real SQLite and local probes; model and product transport fixtures."""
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
from enterprise_clock import EnterpriseClock
from enterprise_proxy_preaction import EnterprisePreactionOwner
from lab_enterprise_component_proxies import EnterpriseProxy,KINDS
from test_enterprise_proxy_preaction_binding import context
from test_enterprise_proxy_preaction_review import answer
from test_enterprise_proxy_ai_review import A,C,RID


class FreshLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ledger=InvocationLedger(self.temp.name)
        self.ctx=None

    def reader(self,rid):
        if rid!=RID or self.ctx is None:raise ValueError("unavailable context")
        return deepcopy(self.ctx)

    def publication(self,rows,*args):
        self.ctx=context(rows)
        return {"core":self.ctx[0],"production_authorized":False,"stored_evidence":self.ctx[1]["evidence"]}

    def execute(self,owner,receipt,ledger=None):
        return (ledger or self.ledger).execute_enterprise_preaction(owner,receipt,18110,"fixture",18112,self.reader,A,C)

    def test_completed_review_reopens_without_provider(self):
        with EnterpriseProxy("NAS_PROTOCOL_UNAVAILABLE") as target:
            owner=EnterprisePreactionOwner(target);target.inject();receipt=owner.observe()
            with patch("enterprise_proxy_preaction_review.call",side_effect=answer) as calls,patch("core_ingest.create_and_persist",side_effect=self.publication) as create:
                first=self.execute(owner,receipt)
                self.assertEqual(calls.call_count,2);create.assert_called_once()
                with self.assertRaises(ValueError):self.execute(owner,receipt,InvocationLedger(self.temp.name))
                self.assertEqual(calls.call_count,2);create.assert_called_once()
        with patch("enterprise_proxy_preaction_review.call") as calls,patch("core_ingest.create_and_persist") as create:
            clock=EnterpriseClock(self.temp.name)
            snapshot=InvocationLedger.enterprise_preaction_snapshot(clock,self.reader,RID)
            self.assertEqual(snapshot["assessment"],first["assessment"])
            self.assertEqual(snapshot["binding"],first["binding"])
            self.assertEqual(snapshot["receipt_sha256"],first["receipt_sha256"])
            self.assertIs(snapshot["receipt_persisted"],True)
            self.assertIs(snapshot["inference_performed"],False)
            self.assertIs(snapshot["live_freshness_attested"],False)
            self.assertEqual(snapshot,InvocationLedger.enterprise_preaction_snapshot(clock,self.reader,RID,first["review_id"]))
            with self.assertRaises(KeyError):InvocationLedger.enterprise_preaction_snapshot(clock,self.reader,RID,"EPAI-"+"f"*32)
            calls.assert_not_called();create.assert_not_called()

    def test_failed_publication_never_automatically_retried(self):
        with EnterpriseProxy("VCENTER_API_DOWN") as target:
            owner=EnterprisePreactionOwner(target);target.inject();receipt=owner.observe()
            with patch("enterprise_proxy_preaction_review.call",side_effect=answer) as calls,patch("core_ingest.create_and_persist",side_effect=ValueError("incomplete product write")) as create:
                with self.assertRaises(ValueError):self.execute(owner,receipt)
                with self.assertRaises(ValueError):self.execute(owner,receipt,InvocationLedger(self.temp.name))
                self.assertEqual(calls.call_count,2);create.assert_called_once()
            with closing(self.ledger.clock.connect()) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_enterprise_preaction_attempts").fetchone()[0],1)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_enterprise_preaction_reviews").fetchone()[0],0)

    def test_failed_inference_reservation_and_missing_review(self):
        with EnterpriseProxy("NETWORK_PACKET_LOSS") as target:
            owner=EnterprisePreactionOwner(target);target.inject();receipt=owner.observe()
            with patch("enterprise_proxy_preaction_review.call",side_effect=ValueError("transport fixture unavailable")) as calls,patch("core_ingest.create_and_persist") as create:
                with self.assertRaises(ValueError):self.execute(owner,receipt)
                with self.assertRaises(ValueError):self.execute(owner,receipt,InvocationLedger(self.temp.name))
                calls.assert_called_once();create.assert_not_called()
            with self.assertRaises(KeyError):InvocationLedger.enterprise_preaction_snapshot(self.ledger.clock,self.reader,RID)

    def test_rehashed_record_and_missing_attempt_rejected(self):
        with EnterpriseProxy("NAS_PROTOCOL_UNAVAILABLE") as target:
            owner=EnterprisePreactionOwner(target);target.inject();receipt=owner.observe()
            with patch("enterprise_proxy_preaction_review.call",side_effect=answer),patch("core_ingest.create_and_persist",side_effect=self.publication):
                self.execute(owner,receipt)
        with closing(self.ledger.clock.connect()) as db:
            raw,sha=db.execute("SELECT payload,payload_hash FROM ai_enterprise_preaction_reviews").fetchone()
        record=json.loads(raw);record["binding"]["action_authorized"]=True
        with closing(self.ledger.clock.connect()) as db,db:
            db.execute("UPDATE ai_enterprise_preaction_reviews SET payload=?,payload_hash=?",(json.dumps(record),digest(record)))
        with self.assertRaises(ValueError):InvocationLedger.enterprise_preaction_snapshot(self.ledger.clock,self.reader,RID)
        with closing(self.ledger.clock.connect()) as db,db:
            db.execute("UPDATE ai_enterprise_preaction_reviews SET payload=?,payload_hash=?",(raw,sha))
            db.execute("DELETE FROM ai_enterprise_preaction_attempts")
        with self.assertRaises(ValueError):InvocationLedger.enterprise_preaction_snapshot(self.ledger.clock,self.reader,RID)


if __name__=="__main__":
    unittest.main()
