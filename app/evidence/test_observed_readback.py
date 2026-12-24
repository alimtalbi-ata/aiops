import unittest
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
            self.result = (b"original-source", "abc", "EVD-1")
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

    def test_foreign_principal_never_queries_evidence(self):
        db = DB()
        with self.assertRaises(AdmissionDenied):
            read_observed_for_principal(
                conn=db, principal={**PRINCIPAL, "tenant_id": "tenant-b"},
                tenant_id="tenant-a", run_id=RUN, external_id="phase-baseline")
        self.assertEqual(len(db.queries), 0)

    def test_invalid_external_id_never_queries(self):
        db = DB()
        with self.assertRaises(ValueError):
            read_observed_for_principal(
                conn=db, principal=PRINCIPAL, tenant_id="tenant-a",
                run_id=RUN, external_id="")
        self.assertEqual(db.queries, [])


if __name__ == "__main__":
    unittest.main()
