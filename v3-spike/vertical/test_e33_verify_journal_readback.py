"""Real SQLite in a private temp directory; no target or Core call."""
from copy import deepcopy
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from e33_verify_journal_readback import bind_from_journal, read_completed_hash
from e33_verify_measurement import digest
from test_e33_verify_measurement import ARGS, RUN, TARGET, result

ADMISSION = "LAB-" + "c"*32


class JournalReadback(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "attempt.db"
        self.row = result(3)
        self.hash = digest(self.row["effect"])
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("CREATE TABLE n8n_e33_action_attempts (admission_id TEXT PRIMARY KEY,"
                       "run_id TEXT NOT NULL UNIQUE,target_id TEXT NOT NULL UNIQUE,state TEXT NOT NULL,"
                       "payload TEXT NOT NULL,payload_hash TEXT NOT NULL)")
            db.execute("INSERT INTO n8n_e33_action_attempts VALUES (?,?,?,?,?,?)",
                       (ADMISSION, RUN, TARGET, "COMPLETED", json.dumps(self.row["effect"]), self.hash))

    def test_exact_persisted_receipt_and_negative_measurement(self):
        before = self.db.read_bytes()
        proof=bind_from_journal(self.row, journal=self.db, admission_id=ADMISSION, **ARGS)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(proof["action_sha256"], self.hash)
        self.assertEqual(proof["measured_verdict"], "NOT_RECOVERED")
        self.assertIs(proof["canonical_verify"], False)
        altered=deepcopy(self.row)
        altered["effect"]["completed_at"]="2026-12-10T19:22:12Z"
        altered["readback"]["action_sha256"]=digest(altered["effect"])
        with self.assertRaisesRegex(ValueError, "persisted action"):
            bind_from_journal(altered, journal=self.db, admission_id=ADMISSION, **ARGS)

    def test_reserved_altered_borrowed_or_missing_journals_rejected(self):
        def read(p=self.db):
            return read_completed_hash(p, run_id=RUN,target_id=TARGET,admission_id=ADMISSION)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE n8n_e33_action_attempts SET state='RESERVED'")
        with self.assertRaisesRegex(ValueError, "not available"):
            read()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE n8n_e33_action_attempts SET state='COMPLETED',payload='{}'")
        with self.assertRaisesRegex(ValueError, "payload mismatch"):
            read()
        missing=self.db.parent / "missing.db"
        with self.assertRaises(FileNotFoundError):
            read(missing)
        self.assertFalse(missing.exists())
        alias=self.db.parent / "alias.db"
        alias.symlink_to(self.db)
        with self.assertRaisesRegex(ValueError, "private journal"):
            read(alias)
