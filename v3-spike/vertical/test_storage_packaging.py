"""Single-record export from the real private SQLite register."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
import unittest
from unittest.mock import patch
from ai_invocation_ledger import InvocationLedger
from enterprise_clock import EnterpriseClock
from storage_history_export import export_one
from storage_native_coordinator import private_binding,execute
from test_storage_p2_ledger import fresh,challenge,A,C

class StoragePackagingTests(unittest.TestCase):
    def test_isolated_export_no_overwrite_no_inference(self):
        with TemporaryDirectory() as root:
            parent=Path(root)
            source=parent/"source";source.mkdir(mode=0o700)
            destination=parent/"history"
            data=fresh()
            ledger=InvocationLedger(source)
            with patch("dual_model_advisory.call",side_effect=challenge):
                original=ledger.execute_storage(lambda:data,A,C)
            with closing(ledger.clock.connect()) as db,db:
                # An unrelated reserved Run must not be copied.
                db.execute("INSERT INTO ai_storage_review_attempts VALUES(?,?,'RESERVED',NULL,NULL)",
                           ("RUN-AAAAAAAAAAAAAAAA","0"*64))
            with patch("dual_model_advisory.call",side_effect=AssertionError("unexpected inference")):
                receipt=export_one(source,destination,original["run_id"])
                self.assertEqual(receipt["record_sha256"],original["record_sha256"])
                clock=EnterpriseClock.open_historical(destination)
                self.assertEqual(InvocationLedger.storage_review_snapshot(clock,original["run_id"]),original)
                with closing(clock.connect()) as db:
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_storage_review_attempts").fetchone()[0],1)
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_invocation_reviews").fetchone()[0],0)
                with self.assertRaises(FileExistsError):export_one(source,destination,original["run_id"])
                with self.assertRaises(ValueError):export_one(source,parent/"bad","RUN-AAAAAAAAAAAAAAAA")
                self.assertFalse((parent/"bad").exists())

    def test_private_binding_and_explicit_activation(self):
        with TemporaryDirectory() as root:
            path=Path(root)/"storage-binding.json"
            path.write_text('{"a":1}')
            path.chmod(0o600)
            self.assertEqual(private_binding(path),{"a":1})
            path.chmod(0o644)
            with self.assertRaises(ValueError):private_binding(path)
            with patch.dict(os.environ,{"AIOPS_V3_STORAGE_COORDINATOR_LAB":"0"}):
                with self.assertRaises(ValueError):execute(Path(root),18101,18102,18103,"x"*32)
