import base64
import hashlib
import unittest
from observed_scope import AdmissionDenied
from observed_write import write_observed_once, ObservedWriteConflict

RUN = "RUN-1234567890ABCDEF"
RAW = b"original-source"
SHA = hashlib.sha256(RAW).hexdigest()
PRINCIPAL = {"subject": "trusted-service", "tenant_id": "tenant-a", "verified": True}


class Cursor:
    def __init__(self, db):
        self.db = db
        self.row = None
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def execute(self, query, params):
        self.db.queries.append((query, params))
        if "observed_run_owners" in query:
            self.row = ("tenant-a",)
        elif "insert into aiops.observed_evidence" in query:
            self.row = None if self.db.replay else ("EVD-1", "baseline", SHA, RAW)
        else:
            self.row = self.db.existing
    def fetchone(self):
        return self.row


class DB:
    def __init__(self, replay=False, existing=None):
        self.replay = replay
        self.existing = existing
        self.queries = []
    def cursor(self):
        return Cursor(self)


class WriteTests(unittest.TestCase):
    def call(self, db, **changes):
        args = dict(conn=db, principal=PRINCIPAL, tenant_id="tenant-a",
                    run_id=RUN, external_id="baseline",
                    source_base64=base64.b64encode(RAW).decode(),
                    source_sha256=SHA, idempotency_key="a"*64,
                    evidence_id="EVD-1")
        args.update(changes)
        return write_observed_once(**args)

    def test_insert(self):
        db = DB()
        self.assertTrue(self.call(db)["inserted"])
        self.assertEqual(len(db.queries), 2)

    def test_identical_replay(self):
        db = DB(replay=True, existing=("EVD-1", "baseline", SHA, RAW))
        self.assertFalse(self.call(db)["inserted"])

    def test_conflicting_replay(self):
        db = DB(replay=True, existing=("EVD-1", "baseline", SHA, b"tampered"))
        with self.assertRaises(ObservedWriteConflict):
            self.call(db)

    def test_foreign_principal_zero_writes(self):
        db = DB()
        with self.assertRaises(AdmissionDenied):
            self.call(db, principal={**PRINCIPAL, "tenant_id": "foreign"})
        self.assertEqual(db.queries, [])

    def test_unknown_database_outcome_is_not_retried(self):
        class UnknownCommitCursor(Cursor):
            def execute(self, query, params):
                if "insert into aiops.observed_evidence" in query:
                    self.db.attempts += 1
                    raise ConnectionError("connection lost after possible commit")
                super().execute(query, params)

        class UnknownCommitDB(DB):
            def __init__(self):
                super().__init__()
                self.attempts = 0
            def cursor(self):
                return UnknownCommitCursor(self)

        db = UnknownCommitDB()
        with self.assertRaisesRegex(ConnectionError, "possible commit"):
            self.call(db)
        self.assertEqual(db.attempts, 1)

    def test_invalid_evidence_id_zero_db_calls(self):
        for evidence_id in (None, 42, [], {}, ""):
            db = DB()
            with self.subTest(evidence_id=evidence_id):
                with self.assertRaises(ValueError):
                    self.call(db, evidence_id=evidence_id)
                self.assertEqual(db.queries, [])

    def test_bad_source_zero_db_calls(self):
        db = DB()
        with self.assertRaises(ValueError):
            self.call(db, source_sha256="0"*64)
        self.assertEqual(db.queries, [])


if __name__ == "__main__":
    unittest.main()
