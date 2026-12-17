import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock

from e17_submission_journal import SubmissionJournal

RUN = 'RUN-' + 'A' * 16
APP = {'receipt_id': 'HITL-' + 'a' * 32, 'receipt_sha256': 'b' * 64}
OK = {'classification': 'V3_E17_PRODUCT_WORKER_SUBMITTED', 'workflow_id': RUN,
      'run_id': RUN, 'executor': 'temporal', 'production_authorized': False}


class Clock:
    def __init__(self, path):
        self.path = path

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.execute('PRAGMA synchronous=FULL')
        return db


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.clock = Clock(Path(self.temp.name) / 'lab.sqlite3')
        self.journal = SubmissionJournal(self.clock)

    def test_persisted_success_no_resubmit(self):
        post = Mock(return_value=(200, OK))
        result = self.journal.submit(post, RUN, APP)
        self.assertEqual(result['state'], 'SUBMITTED')
        self.assertEqual(result['verification'], 'UNKNOWN')
        second = SubmissionJournal(self.clock).submit(post, RUN, APP)
        self.assertEqual(second['disposition'], 'ALREADY_ATTEMPTED')
        self.assertEqual(second['state'], 'SUBMITTED')
        post.assert_called_once()

    def test_timeout_remains_unknown_after_reopen(self):
        post = Mock(side_effect=TimeoutError())
        self.assertEqual(self.journal.submit(post, RUN, APP)['state'], 'UNKNOWN')
        second = SubmissionJournal(self.clock).submit(post, RUN, APP)
        self.assertEqual(second['state'], 'UNKNOWN')
        self.assertEqual(second['disposition'], 'ALREADY_ATTEMPTED')
        post.assert_called_once()

    def test_crash_after_admission_never_retries(self):
        post = Mock(side_effect=KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            self.journal.submit(post, RUN, APP)
        self.assertEqual(SubmissionJournal(self.clock).submit(post, RUN, APP)['state'], 'UNKNOWN')
        post.assert_called_once()

    def test_concurrent_submission_claimed_before_send(self):
        entered, release = threading.Event(), threading.Event()
        def transport(*args):
            entered.set()
            if not release.wait(5):
                raise TimeoutError()
            return 200, OK
        post = Mock(side_effect=transport)
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.journal.submit, post, RUN, APP)
            try:
                self.assertTrue(entered.wait(5))
                second = pool.submit(SubmissionJournal(self.clock).submit, post, RUN, APP).result(5)
                self.assertEqual(second['state'], 'UNKNOWN')
                self.assertEqual(second['disposition'], 'ALREADY_ATTEMPTED')
            finally:
                release.set()
            self.assertEqual(first.result(5)['state'], 'SUBMITTED')
        post.assert_called_once()

    def test_conflicting_bindings_and_invalid_input_never_send(self):
        post = Mock(return_value=(200, OK))
        self.journal.submit(post, RUN, APP)
        for run, app in [(RUN, {**APP, 'receipt_sha256': 'c'*64}),
                         (RUN, {**APP, 'receipt_id': 'HITL-' + 'c'*32}),
                         ('RUN-' + 'B'*16, APP), ('bad', APP), (RUN, {}),
                         (RUN, {**APP, 'command': 'other'})]:
            with self.subTest(run=run, app=app), self.assertRaises(ValueError):
                self.journal.submit(post, run, app)
        post.assert_called_once()


if __name__ == '__main__':
    unittest.main()
