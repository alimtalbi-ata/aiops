import unittest,tempfile,json
from contextlib import closing
from copy import deepcopy
from unittest.mock import patch
from ai_invocation_ledger import InvocationLedger
from test_dependency_ai_review import A,C,fake
from test_dependency_verify_readback import context,RID
from lab_service_dependency_fixtures import campaign

class DependencyLedgerTests(unittest.TestCase):
    def setUp(self):
        self.root=tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.c=context(campaign("CACHE_CONNECTION_FAILURE"))
        self.ledger=InvocationLedger(self.root.name)
    def load(self,rid):
        return deepcopy(self.c)
    def test_persistence_reopen_and_no_inference_on_replay(self):
        with patch("dependency_ai_review.call",side_effect=fake) as calls:
            out=self.ledger.execute_dependency(self.load,RID,A,C)
            self.assertEqual(calls.call_count,2)
            reopened=InvocationLedger(self.root.name)
            self.assertEqual(reopened.read_dependency(out["review_id"],self.load,RID),out)
            self.assertEqual(reopened.execute_dependency(self.load,RID,A,C),out)
            self.assertEqual(calls.call_count,2)
        self.assertTrue(out["receipt_persisted"])
        self.assertEqual(out["assessment"]["state"],"OBSERVATION_SUPPORTED")
        self.assertFalse(out["assessment"]["action_authorized"])
        with self.assertRaises(ValueError):reopened.read_decision(out["review_id"])
        with tempfile.TemporaryDirectory() as restored:
            copy=InvocationLedger(restored)
            with closing(reopened.clock.connect()) as src,closing(copy.clock.connect()) as dest:src.backup(dest)
            self.assertEqual(copy.read_dependency(out["review_id"],self.load,RID),out)
    def test_readonly_lookup_after_reopen_and_pair_change(self):
        with patch("dependency_ai_review.call",side_effect=fake) as calls:
            with self.assertRaises(KeyError):
                self.ledger.find_dependency(self.load,RID,A,C)
            calls.assert_not_called()
            saved=self.ledger.execute_dependency(self.load,RID,A,C)
            self.assertEqual(calls.call_count,2)
            reopened=InvocationLedger(self.root.name)
            self.assertEqual(reopened.find_dependency(self.load,RID,A,C),saved)
            with self.assertRaises(KeyError):
                reopened.find_dependency(self.load,RID,{**A,"model":"other-a"},C)
            self.c=context(campaign("CACHE_CONNECTION_FAILURE",restore=False))
            with self.assertRaises(KeyError):
                reopened.find_dependency(self.load,RID,A,C)
            self.assertEqual(calls.call_count,2)
    def test_corruption_and_wrong_context(self):
        with patch("dependency_ai_review.call",side_effect=fake):
            out=self.ledger.execute_dependency(self.load,RID,A,C)
        with self.assertRaises(ValueError):
            self.ledger.read_dependency(out["review_id"],self.load,"RUN-"+"B"*16)
        with closing(self.ledger.clock.connect()) as db,db:
            db.execute("UPDATE ai_dependency_reviews SET payload_hash=?",("0"*64,))
        with self.assertRaises(ValueError):
            self.ledger.read_dependency(out["review_id"],self.load,RID)
    def test_changed_archive_cannot_replay_receipt(self):
        with patch("dependency_ai_review.call",side_effect=fake):
            out=self.ledger.execute_dependency(self.load,RID,A,C)
        self.c=context(campaign("CACHE_CONNECTION_FAILURE",restore=False))
        with self.assertRaises(ValueError):
            self.ledger.read_dependency(out["review_id"],self.load,RID)

if __name__=="__main__":unittest.main()
