"""Regression guard for the existing historical corpus; no runtime changes."""
import sqlite3
import unittest
from enterprise_context import DOCUMENTS, digest
from enterprise_corpus import initial_rows, store, catalog_at, version_row
from sre_skill_candidate import candidate

class SreCorpusCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE corpus(doc_id TEXT, version INTEGER, valid_from_tick INTEGER, payload TEXT, payload_hash TEXT, PRIMARY KEY(doc_id,version))")
        store(self.db, initial_rows(1))

    def test_existing_catalog_stable(self):
        before = digest(catalog_at(self.db, 1))
        candidate("NODE-CI-ENT-POD-PAY")
        self.assertEqual(digest(catalog_at(self.db, 1)), before)
        self.assertEqual(len(catalog_at(self.db, 1)), len(DOCUMENTS))

    def test_unregistered_reference_rejected_without_rewriting_history(self):
        before = digest(catalog_at(self.db, 1))
        row = candidate("NODE-CI-ENT-POD-PAY")
        store(self.db, [version_row(row, 2, 1)])
        self.assertEqual(digest(catalog_at(self.db, 1)), before)
        with self.assertRaisesRegex(ValueError, "corrupt corpus version"):
            catalog_at(self.db, 2)

if __name__ == "__main__":
    unittest.main()
