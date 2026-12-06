"""Actual local SQLite, synthetic contract inputs; no target or Worker execution."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import tempfile
from threading import Barrier
import unittest

from dependency_cache_owner_attempts import CacheOwnerAttempts
from policy.lab_autonomy import digest
from policy import test_e32_cache_admission as fixtures


class CacheOwnerAttemptsTest(unittest.TestCase):
    setUp = fixtures.E32CacheJournalTest.setUp
    connect = fixtures.E32CacheJournalTest.connect
    owner = fixtures.E32CacheJournalTest.owner
    journal = fixtures.E32CacheJournalTest.journal

    def inputs(self):
        journal = self.journal()
        issued = journal.issue(self.review)
        used = journal.consume(issued['admission_id'], issued['admission_sha256'], self.rid)
        prepared = self.packet["prepared"]
        args = dict(issued, review_id=self.review, plan_sha256=digest(prepared))
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.attempt_path = Path(scratch.name) / "attempts.db"
        outcome = dict(args, classification="SYNTHETIC_E32_LOCAL_FIXTURE_ACTION",
            status="FIXTURE_ACTION_COMPLETED", binding=used["binding"],
            policy_readback_sha256=digest(used), consumed_at=used["consumed_at"],
            completed_at=datetime.now(timezone.utc).isoformat(), worker_action_verified=False,
            learn_eligible=False, production_authorized=False, executed_on_host=False,
            operational_decision="DENY")
        return (self.run, args, used, prepared), outcome

    def attempts(self):
        return CacheOwnerAttempts(lambda: sqlite3.connect(self.attempt_path))

    def test_receipt_is_read_after_reopening_and_not_a_verify_verdict(self):
        args, result = self.inputs()
        self.attempts().reserve(*args)
        self.assertEqual(self.attempts().complete(*args, result), result)
        self.assertEqual(self.attempts().read_completed(args[1]["admission_id"]), result)
        self.assertFalse(result["worker_action_verified"])
        self.assertFalse(result["learn_eligible"])
        with self.assertRaises(ValueError):
            self.attempts().complete(*args, result)

    def test_unknown_completion_cannot_be_read_or_retried_after_restart(self):
        args, _ = self.inputs()
        self.attempts().reserve(*args)
        with self.assertRaises(ValueError):
            self.attempts().read_completed(args[1]["admission_id"])
        with self.assertRaises(ValueError):
            self.attempts().reserve(*args)
        new = deepcopy(args)
        new[1]["admission_id"] = new[2]["admission_id"] = "LAB-" + "0" * 32
        with self.assertRaises(ValueError):
            self.attempts().reserve(*new)

    def test_concurrent_reservations_have_one_winner(self):
        args, _ = self.inputs()
        barrier = Barrier(2)
        def contender():
            barrier.wait(timeout=5)
            try:
                self.attempts().reserve(*args)
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(lambda _: contender(), range(2))), [False, True])

    def test_pending_or_foreign_consumption_cannot_reserve(self):
        args, _ = self.inputs()
        for change in ({"classification":"E32_CACHE_POLICY_ISSUED_ONLY"},
                       {"production_authorized":True}, {"admission_id":"LAB-" + "0" * 32}):
            run, request, used, prepared = args
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.attempts().reserve(run, request, dict(used, **change), prepared)
        self.assertFalse(self.attempt_path.exists())

    def test_bad_receipt_or_tampered_persistence_is_not_completion(self):
        args, result = self.inputs()
        self.attempts().reserve(*args)
        with self.assertRaises(ValueError):
            self.attempts().complete(*args, dict(result, worker_action_verified=True))
        self.attempts().complete(*args, result)
        with sqlite3.connect(self.attempt_path) as db:
            db.execute("UPDATE e32_cache_owner_attempt SET receipt='{}'")
        with self.assertRaises(ValueError):
            self.attempts().read_completed(args[1]["admission_id"])
