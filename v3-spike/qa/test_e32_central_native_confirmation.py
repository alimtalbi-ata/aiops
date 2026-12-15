"""Only the new adapter contract; no Docker, action, SQL or new workflow."""
import unittest
from unittest.mock import Mock, patch

from dependency_cache_native_snapshot import reconcile_completed_cache

RID = "RUN-" + "A" * 16
INC = "INC-CI-INGEST-" + "b" * 32
PIN = "11111111-2222-4444-8888-111111111111"
INSTALL = "22222222-3333-4444-8888-222222222222"
SHA = "a" * 40


class ConfirmationContract(unittest.TestCase):
    def setUp(self):
        self.read = Mock()
        self.connect = Mock()
        self.confirm = Mock(return_value=True)
        self.args = dict(installation_id=INSTALL, source_sha=SHA,
                         temporal_run_id=PIN, owner_directory="/state",
                         read_job_completion=self.read, env={},
                         connect_temporal=self.connect, expected_verdict="NOT_RECOVERED")

    def test_missing_confirmation_never_enters_core_or_readers(self):
        with patch("core.v3_e32_native_reconcile.reconcile_native") as core:
            for missing in (None, True, {"result": "PASS"}):
                with self.subTest(missing=missing), self.assertRaisesRegex(
                        ValueError, "confirmation unavailable"):
                    reconcile_completed_cache(RID, INC, **self.args,
                                              confirm_runtime=missing)
            core.assert_not_called()
        self.read.assert_not_called()
        self.connect.assert_not_called()

    def test_passes_same_trusted_confirmation_to_guarded_core(self):
        with patch("core.v3_e32_native_reconcile.reconcile_native",
                   return_value={"status": "BLOCKED"}) as core:
            result = reconcile_completed_cache(RID, INC, **self.args,
                                               confirm_runtime=self.confirm)
        self.assertEqual(result, {"status": "BLOCKED"})
        args, kw = core.call_args
        self.assertEqual(args, (RID, INC))
        self.assertEqual(kw["installation_id"], INSTALL)
        self.assertEqual(kw["source_sha"], SHA)
        self.assertEqual(kw["temporal_run_id"], PIN)
        self.assertIs(kw["confirm_runtime"], self.confirm)
        self.assertTrue(callable(kw["acquire_snapshot"]))
        self.confirm.assert_not_called()  # Core owns the post-acquisition call.
        self.read.assert_not_called()
        self.connect.assert_not_called()
