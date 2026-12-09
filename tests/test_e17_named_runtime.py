"""Narrow launcher gate and no-retry journal wait; no network or TLS fixture."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock
from contextlib import closing
from enterprise_clock import EnterpriseClock
from e17_submission_journal import SubmissionJournal
from portal.e17_named_runtime import preflight, wait_submission


class RuntimeGate(unittest.TestCase):
    def test_explicit_profile_required_before_tls_or_run(self):
        with patch.dict("os.environ",{},clear=True):
            with self.assertRaises(ValueError):
                preflight()

    def test_only_confirmed_submission_unblocks_readback_no_retry(self):
        with TemporaryDirectory() as tmp:
            clock=EnterpriseClock(Path(tmp).resolve())
            SubmissionJournal(clock)
            rid="RUN-"+"A"*16
            binding=("HITL-"+"b"*32,"c"*64)
            server=Mock(should_exit=False)
            thread=Mock()
            thread.is_alive.return_value=True
            with closing(clock.connect()) as c,c:
                c.execute("INSERT INTO e17_submission_attempts VALUES (?,?,?,'UNKNOWN')",(rid,*binding))
            with self.assertRaises(TimeoutError):
                wait_submission(clock,rid,server,thread,timeout=0)
            with closing(clock.connect()) as c,c:
                self.assertEqual(c.execute("SELECT state FROM e17_submission_attempts").fetchone(),("UNKNOWN",))
                c.execute("UPDATE e17_submission_attempts SET state='SUBMITTED'")
            self.assertEqual(wait_submission(clock,rid,server,thread,timeout=1),binding)
