"""Focused negative tests for private exact-Run ownership index."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from portal.e17_run_ownership_store import RunOwnershipStore

RUN = "RUN-0123456789ABCDEF"
INC = "INC-CI-INGEST-" + "a" * 32
DIGEST = "b" * 64


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.store = RunOwnershipStore(self.db)
        self.store.initialize()

    def tearDown(self):
        self.db.close()

    def test_unknown_run_has_no_owner(self):
        self.assertIsNone(self.store.resolve(INC, RUN, DIGEST))

    def test_exact_record_resolves(self):
        self.store.record(RUN, INC, "tenant-a", DIGEST)
        self.assertEqual(self.store.resolve(INC, RUN, DIGEST), "tenant-a")

    def test_foreign_incident_and_context_deny(self):
        self.store.record(RUN, INC, "tenant-a", DIGEST)
        self.assertIsNone(self.store.resolve("INC-CI-INGEST-" + "c"*32, RUN, DIGEST))
        self.assertIsNone(self.store.resolve(INC, RUN, "c"*64))

    def test_cannot_transfer_tenant(self):
        self.store.record(RUN, INC, "tenant-a", DIGEST)
        with self.assertRaises(ValueError):
            self.store.record(RUN, INC, "tenant-b", DIGEST)
        self.assertEqual(self.store.resolve(INC, RUN, DIGEST), "tenant-a")

    def test_cannot_rebind_incident_or_digest(self):
        self.store.record(RUN, INC, "tenant-a", DIGEST)
        with self.assertRaises(ValueError):
            self.store.record(RUN, INC, "tenant-a", "c"*64)
        self.assertEqual(self.store.resolve(INC, RUN, DIGEST), "tenant-a")

    def test_rejects_malformed_and_empty_tenant(self):
        with self.assertRaises(ValueError):
            self.store.record(RUN, INC, "", DIGEST)
        with self.assertRaises(ValueError):
            self.store.record("bad", INC, "tenant-a", DIGEST)

    def test_restart_persists_owner(self):
        with tempfile.TemporaryDirectory() as folder:
            filename = str(Path(folder) / "owners.sqlite")
            first = sqlite3.connect(filename)
            owner = RunOwnershipStore(first)
            owner.initialize()
            owner.record(RUN, INC, "tenant-a", DIGEST)
            first.close()
            second = sqlite3.connect(filename)
            try:
                self.assertEqual(RunOwnershipStore(second).resolve(INC, RUN, DIGEST), "tenant-a")
            finally:
                second.close()


if __name__ == "__main__":
    unittest.main()
