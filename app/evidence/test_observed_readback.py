import unittest
import hashlib
from observed_readback import read_observed_for_principal
from observed_scope import AdmissionDenied

RUN = "RUN-1234567890ABCDEF"
PRINCIPAL = {"subject": "trusted-service", "tenant_id": "tenant-a", "verified": True}


class Cursor:
    def __init__(self, db):
        self.db = db
        self.result = None
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def execute(self, query, params):
        self.db.queries.append((query, params))
        if "observed_run_owners" in query:
            self.result = ("tenant-a",)
        else:
            self.result = (b"original-source", hashlib.sha256(b"original-source").hexdigest(), "EVD-1")
    def fetchone(self):
        return self.result


class DB:
    def __init__(self):
        self.queries = []
    def cursor(self):
        return Cursor(self)


class ReadbackTests(unittest.TestCase):
    def test_authorized_read_uses_bound_parameters(self):
        db = DB()
        result = read_observed_for_principal(
            conn=db, principal=PRINCIPAL, tenant_id="tenant-a",
            run_id=RUN, external_id="phase-baseline")
        self.assertEqual(result["source_bytes"], b"original-source")
        self.assertEqual(len(db.queries), 2)
        self.assertEqual(db.queries[1][1], ("tenant-a", RUN, "phase-baseline"))

    def test_stored_digest_mismatch_fails_closed(self):
        class TamperedDB(DB):
            def cursor(self):
                cursor = Cursor(self)
                original = cursor.execute
                def execute(query, params):
                    original(query, params)
                    if "from aiops.observed_evidence" in query:
                        cursor.result = (b"tampered", "0"*64, "EVD-1")
                cursor.execute = execute
                return cursor
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            read_observed_for_principal(
                conn=TamperedDB(), principal=PRINCIPAL, tenant_id="tenant-a",
                run_id=RUN, external_id="phase-baseline")

    def test_foreign_principal_never_queries_evidence(self):
        db = DB()
        with self.assertRaises(AdmissionDenied):
            read_observed_for_principal(
                conn=db, principal={**PRINCIPAL, "tenant_id": "tenant-b"},
                tenant_id="tenant-a", run_id=RUN, external_id="phase-baseline")
        self.assertEqual(len(db.queries), 0)

    def test_missing_evidence_returns_none(self):
        class MissingEvidenceDB(DB):
            def cursor(self):
                cursor = Cursor(self)
                original = cursor.execute
                def execute(query, params):
                    original(query, params)
                    if "from aiops.observed_evidence" in query:
                        cursor.result = None
                cursor.execute = execute
                return cursor
        db = MissingEvidenceDB()
        self.assertIsNone(read_observed_for_principal(
            conn=db, principal=PRINCIPAL, tenant_id="tenant-a",
            run_id=RUN, external_id="absent"))
        self.assertEqual(len(db.queries), 2)

    def test_missing_owner_never_queries_evidence(self):
        class MissingOwnerDB(DB):
            def cursor(self):
                cursor = Cursor(self)
                original = cursor.execute
                def execute(query, params):
                    original(query, params)
                    if "observed_run_owners" in query:
                        cursor.result = None
                cursor.execute = execute
                return cursor
        db = MissingOwnerDB()
        with self.assertRaises(AdmissionDenied):
            read_observed_for_principal(
                conn=db, principal=PRINCIPAL, tenant_id="tenant-a",
                run_id=RUN, external_id="baseline")
        self.assertEqual(len(db.queries), 1)

    def test_non_string_external_id_never_queries(self):
        for external_id in (None, 42, [], {}):
            db = DB()
            with self.subTest(external_id=external_id):
                with self.assertRaises(ValueError):
                    read_observed_for_principal(
                        conn=db, principal=PRINCIPAL, tenant_id="tenant-a",
                        run_id=RUN, external_id=external_id)
                self.assertEqual(db.queries, [])

    def test_invalid_external_id_never_queries(self):
        db = DB()
        with self.assertRaises(ValueError):
            read_observed_for_principal(
                conn=db, principal=PRINCIPAL, tenant_id="tenant-a",
                run_id=RUN, external_id="")
        self.assertEqual(db.queries, [])


if __name__ == "__main__":
    unittest.main()
