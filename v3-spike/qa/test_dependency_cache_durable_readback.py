"""Reopen a real local SQLite owner after simulated Temporal; no network on read."""
import hashlib
import sqlite3
import unittest
from unittest.mock import patch

from dependency_cache_durable_readback import DB, durable_owner_readback
from dependency_cache_receipt_join import join
import test_dependency_cache_receipt_join as fixture


class DurableReadbackTest(unittest.TestCase):
    setUp=fixture.CacheRecipeJoinTest.setUp
    complete=fixture.CacheRecipeJoinTest.complete
    receipts=fixture.CacheRecipeJoinTest.receipts

    def prepare(self,recovered=True):
        self.joined=join(*self.receipts(recovered),"RECOVERED" if recovered else "NOT_RECOVERED")
        self.path=self.db.rename(self.db.with_name(DB))
        self.target.probe=lambda:self.fail("durable reader tried a new probe")
        self.adapter._completed_action_witness=None

    def read(self,joined=None):
        return durable_owner_readback(self.joined if joined is None else joined,
                                      self.path,self.joined["source_sha"])

    def test_exact_reopen_mode_ro_preserves_bytes_and_run(self):
        self.prepare()
        before=hashlib.sha256(self.path.read_bytes()).hexdigest()
        real=sqlite3.connect
        calls=[]
        def checked(database,**kw):
            self.assertTrue(database.endswith("?mode=ro") and kw.get("uri") is True)
            calls.append(database)
            return real(database,**kw)
        with patch("dependency_cache_owner_attempts.sqlite3.connect",side_effect=checked):
            r=self.read()
        self.assertEqual(len(calls),2)
        self.assertEqual(r["run_id"],self.joined["run_id"])
        self.assertEqual(r["verify_record_sha256"],self.joined["verify_record_sha256"])
        self.assertEqual(r["probe_successes"]["after"],5)
        self.assertEqual(r["new_actions"],0)
        self.assertEqual(self.target.attempts,1)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(),before)
        self.assertFalse(r["service_restart_qualified"])

    def test_unrecovered_remains_unrecovered_after_owner_disposal(self):
        self.prepare(False)
        r=self.read()
        self.assertEqual(r["component_verdict"],"NOT_RECOVERED")
        self.assertEqual(r["probe_successes"]["after"],0)
        self.assertFalse(r["policy_store_reopened"])

    def test_other_run_and_relabelled_result_rejected(self):
        self.prepare(False)
        for mutation in ({"run_id":"RUN-"+"B"*16},{"component_verdict":"RECOVERED"},
                         {"verify_record_sha256":"0"*64},{"policy_readback_sha256":"0"*64}):
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                self.read(self.joined|mutation)

    def test_missing_or_corrupted_verify_is_not_a_pass(self):
        self.prepare()
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE e32_cache_owner_verify SET payload='{}'")
        with self.assertRaises((ValueError,TypeError)):
            self.read()
        self.path.unlink()
        with self.assertRaises((OSError,ValueError)):
            self.read()
        self.assertFalse(self.path.exists())
