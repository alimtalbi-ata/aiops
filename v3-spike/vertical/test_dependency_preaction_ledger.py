import tempfile
import unittest
from contextlib import closing
from copy import deepcopy
from unittest.mock import patch
from ai_invocation_ledger import InvocationLedger
from dependency_preaction import PreactionOwner
from dependency_component_archive import digest
from lab_service_dependency_fixtures import DependencyFixture, KINDS
from test_dependency_preaction_review import A, C, fake
from test_dependency_preaction_evidence import context
from test_dependency_verify_readback import RID

class PreactionLedgerTests(unittest.TestCase):
    def episode(self, ledger, target, *, fail=False):
        owner=PreactionOwner(target)
        target.inject()
        receipt=owner.observe()
        store={}
        def publish(rows):
            if fail:raise OSError("publication unavailable")
            store["context"]=context(rows)
            return RID
        def read(_):return deepcopy(store["context"])
        with patch("dependency_preaction_review.call",side_effect=fake) as calls:
            if fail:
                with self.assertRaises(OSError):
                    ledger.execute_preaction(owner,receipt,publish,read,A,C)
                self.assertEqual(calls.call_count,2)
                with self.assertRaises(ValueError):
                    ledger.execute_preaction(owner,receipt,publish,read,A,C)
                self.assertEqual(calls.call_count,2)
                return owner,receipt
            result=ledger.execute_preaction(owner,receipt,publish,read,A,C)
            self.assertEqual(calls.call_count,2)
            with self.assertRaises(ValueError):
                ledger.execute_preaction(owner,receipt,publish,read,A,C)
            self.assertEqual(calls.call_count,2)
        return result,read

    def test_restart_both_families_no_inference(self):
        for kind in KINDS:
            with tempfile.TemporaryDirectory() as root:
                ledger=InvocationLedger(root)
                with DependencyFixture(kind) as target:
                    result,read=self.episode(ledger,target)
                    self.assertEqual(target.attempts,0)
                with patch("dependency_preaction_review.call",side_effect=AssertionError("unexpected inference")):
                    restored=InvocationLedger(root).read_preaction(result["review_id"],read,RID)
                self.assertEqual(restored,result)
                self.assertTrue(restored["receipt_persisted"])
                self.assertEqual(len(restored["binding"]["bindings"]),3)
                for k in ("live_freshness_attested","action_authorized","production_authorized"):
                    self.assertIs(restored[k],False)

    def test_incomplete_attempt_blocks_retry_across_restart(self):
        with tempfile.TemporaryDirectory() as root, DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
            ledger=InvocationLedger(root)
            owner,receipt=self.episode(ledger,target,fail=True)
            with patch("dependency_preaction_review.call",side_effect=AssertionError("unexpected inference")):
                with self.assertRaises(ValueError):
                    InvocationLedger(root).execute_preaction(owner,receipt,lambda _:RID,lambda _:None,A,C)
            with closing(ledger.clock.connect()) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_preaction_attempts").fetchone()[0],1)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_preaction_reviews").fetchone()[0],0)

    def test_foreign_context_and_corrupt_ledger(self):
        with tempfile.TemporaryDirectory() as root, DependencyFixture("BROKER_CONSUMER_FAILURE") as target:
            ledger=InvocationLedger(root)
            result,read=self.episode(ledger,target)
            rid=result["review_id"]
            with self.assertRaises(ValueError):
                ledger.read_preaction(rid,read,"RUN-0000000000000002")
            with self.assertRaises(KeyError):
                ledger.read_preaction("PAI-"+"0"*32,read,RID)
            bad=read(RID)
            bad[1]["verified_signals"][0]["signal"]["sha256"]="0"*64
            with self.assertRaises(ValueError):
                ledger.read_preaction(rid,lambda _:bad,RID)
            with closing(ledger.clock.connect()) as db,db:
                db.execute("UPDATE ai_preaction_reviews SET payload_hash=?",("0"*64,))
            with self.assertRaises(ValueError):
                ledger.read_preaction(rid,read,RID)


    def test_expiry_during_each_inference_or_publication_is_not_rearmed(self):
        # Only the owner's clock is virtualized. Fixture probes still use
        # actual loopback/consumer measurements and their real monotonic clock.
        from dependency_preaction import MAX_AGE_NS
        for kind in KINDS:
            for stage in ("ANALYST", "CRITIC", "PUBLICATION"):
                with self.subTest(kind=kind,stage=stage), tempfile.TemporaryDirectory() as root, DependencyFixture(kind) as target:
                    ledger=InvocationLedger(root)
                    owner=PreactionOwner(target)
                    target.inject()
                    receipt=owner.observe()
                    store={}
                    with patch("dependency_preaction.time") as clock:
                        clock.monotonic_ns.return_value=owner._fault_ns
                        def expire():
                            clock.monotonic_ns.return_value=owner._fault_ns+MAX_AGE_NS+1
                        def response(*args,**kwargs):
                            result=fake(*args,**kwargs)
                            if args[0]==stage:expire()
                            return result
                        def publish(rows):
                            store["context"]=context(rows)
                            if stage=="PUBLICATION":expire()
                            return RID
                        def read(_):
                            return deepcopy(store["context"])
                        with patch("dependency_preaction_review.call",side_effect=response) as calls:
                            with self.assertRaisesRegex(ValueError,"expired observation"):
                                ledger.execute_preaction(owner,receipt,publish,read,A,C)
                            self.assertEqual(calls.call_count,1 if stage=="ANALYST" else 2)
                            self.assertEqual(bool(store),stage=="PUBLICATION")
                            self.assertEqual(target.attempts,0)
                            # Durable reservation survives a restart. No implicit
                            # model retry or repeat publication is allowed.
                            with self.assertRaisesRegex(ValueError,"previous attempt requires reconciliation"):
                                InvocationLedger(root).execute_preaction(owner,receipt,publish,read,A,C)
                            self.assertEqual(calls.call_count,1 if stage=="ANALYST" else 2)
                            self.assertEqual(target.attempts,0)
                        with closing(ledger.clock.connect()) as db:
                            self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_preaction_attempts").fetchone()[0],1)
                            self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_preaction_reviews").fetchone()[0],0)


    def test_guarded_publication_is_once_and_ambiguous_stays_blocked(self):
        import sqlite3
        from pathlib import Path
        from authority_restore_guard_candidate import provision_witness, snapshot
        from collector_admission_fence import initialize, provision
        from dependency_guarded_publication import GuardedReviewPublisher
        from test_enterprise_catalog_v2 import expanded_graph
        for kind in KINDS:
            for outcome in ("committed","ambiguous","foreign"):
                with self.subTest(kind=kind,outcome=outcome), tempfile.TemporaryDirectory() as root, DependencyFixture(kind) as target:
                    owner=PreactionOwner(target);target.inject();receipt=owner.observe()
                    ledger=InvocationLedger(root)
                    scope=("synthetic-demo",receipt["observation"]["resource"],"COLLECTOR-e32")
                    if outcome=="foreign":
                        scope=("synthetic-demo","NODE-CI-FOREIGN","COLLECTOR-e32")
                    token="a"*64
                    with closing(sqlite3.connect(Path(root)/"authority.db")) as authority, closing(sqlite3.connect(Path(root)/"witness.db")) as witness:
                        initialize(authority);provision(authority,scope,token);provision_witness(authority,witness)
                        guard=GuardedReviewPublisher(authority,witness,scope,token,0,expanded_graph())
                        store={};calls=[]
                        def publish(rows):
                            self.assertEqual(witness.execute("SELECT state FROM guard").fetchone()[0],"BUSY")
                            self.assertEqual(authority.execute("SELECT state FROM collector_fence").fetchone()[0],"PENDING")
                            calls.append(deepcopy(rows));store["context"]=context(rows)
                            if outcome=="ambiguous":
                                raise OSError("uncertain publication")
                            return RID
                        def read(_):return deepcopy(store["context"])
                        with patch("dependency_preaction_review.call",side_effect=fake) as models:
                            if outcome=="committed":
                                result=ledger.execute_preaction(owner,receipt,publish,read,A,C,publication_guard=guard)
                                self.assertEqual(result["binding"]["run_id"],RID)
                                self.assertEqual(authority.execute("SELECT state,episode,run_id,receipt FROM collector_fence").fetchone(),
                                    ("COMMITTED",target.target_id,RID,digest(result["binding"])))
                                self.assertEqual(witness.execute("SELECT state,digest FROM guard").fetchone(),("READY",snapshot(authority)))
                                self.assertEqual(len(result["binding"]["bindings"]),3)
                                self.assertFalse(result["action_authorized"])
                            else:
                                with self.assertRaises(OSError if outcome=="ambiguous" else ValueError):
                                    ledger.execute_preaction(owner,receipt,publish,read,A,C,publication_guard=guard)
                                self.assertEqual(authority.execute("SELECT state FROM collector_fence").fetchone()[0],
                                    "PENDING" if outcome=="ambiguous" else "ARMED")
                                self.assertEqual(witness.execute("SELECT state FROM guard").fetchone()[0],
                                    "BUSY" if outcome=="ambiguous" else "READY")
                            self.assertEqual(models.call_count,2)
                            self.assertEqual(len(calls),0 if outcome=="foreign" else 1)
                            with self.assertRaises(ValueError):
                                InvocationLedger(root).execute_preaction(owner,receipt,publish,read,A,C,publication_guard=guard)
                            self.assertEqual(models.call_count,2)
                            self.assertEqual(len(calls),0 if outcome=="foreign" else 1)
                            self.assertEqual(target.attempts,0)
                            with closing(ledger.clock.connect()) as db:
                                self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_preaction_attempts").fetchone()[0],1)
                                self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_preaction_reviews").fetchone()[0],
                                    1 if outcome=="committed" else 0)

if __name__=="__main__":
    unittest.main()
