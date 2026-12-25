"""SQLite grant ledger tests; no FastAPI, network, or OCI required."""
import sqlite3
import time
import unittest

from portal.e17_read_grant_store import ReadGrantStore
from portal.e17_read_scope import ReadScope, READ_PERMISSION

SCOPE = ReadScope("issuer", "aud", "actor", "tenant-a",
                  "RUN-0123456789ABCDEF", "INC-CI-INGEST-" + "a" * 32, "b" * 64)


class ReadGrantStoreTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.store = ReadGrantStore(self.db)
        self.store.initialize()

    def tearDown(self):
        self.db.close()

    def test_absent_is_not_implicit_grant(self):
        self.assertIsNone(self.store.read(SCOPE))

    def test_exact_grant_persists(self):
        expiry = int(time.time()) + 600
        self.store.grant(SCOPE, expiry)
        self.assertEqual(self.store.read(SCOPE).expires_at, expiry)
        self.assertEqual(self.store.read(SCOPE).permission, READ_PERMISSION)

    def test_foreign_tenant_and_actor_do_not_match(self):
        self.store.grant(SCOPE, int(time.time()) + 600)
        for changes in (("tenant-b", SCOPE.subject), (SCOPE.tenant, "other-actor")):
            foreign = ReadScope(SCOPE.issuer, SCOPE.audience, changes[1],
                                changes[0], SCOPE.run_id, SCOPE.incident_id,
                                SCOPE.context_sha256)
            self.assertIsNone(self.store.read(foreign))

    def test_changed_context_and_run_do_not_match(self):
        self.store.grant(SCOPE, int(time.time()) + 600)
        changed = ReadScope(SCOPE.issuer, SCOPE.audience, SCOPE.subject,
                            SCOPE.tenant, SCOPE.run_id, SCOPE.incident_id, "c" * 64)
        self.assertIsNone(self.store.read(changed))

    def test_revoke_persists_and_does_not_create(self):
        self.store.revoke(SCOPE)
        self.assertIsNone(self.store.read(SCOPE))
        self.store.grant(SCOPE, int(time.time()) + 600)
        self.store.revoke(SCOPE)
        self.assertTrue(self.store.read(SCOPE).revoked)

    def test_revoked_scope_cannot_be_regranted(self):
        self.store.grant(SCOPE, int(time.time()) + 600)
        self.store.revoke(SCOPE)
        self.store.grant(SCOPE, int(time.time()) + 1200)
        self.assertTrue(self.store.read(SCOPE).revoked)

    def test_reject_expired_and_bool_expiry(self):
        with self.assertRaises(ValueError):
            self.store.grant(SCOPE, int(time.time()) - 1)
        with self.assertRaises(ValueError):
            self.store.grant(SCOPE, True)

    def test_malformed_run_and_context_rejected_before_persistence(self):
        for run, digest in (("bad", SCOPE.context_sha256),
                            (SCOPE.run_id, "not-a-digest")):
            invalid = ReadScope(SCOPE.issuer, SCOPE.audience, SCOPE.subject,
                                SCOPE.tenant, run, SCOPE.incident_id, digest)
            with self.assertRaises(ValueError):
                self.store.grant(invalid, int(time.time()) + 600)
            with self.assertRaises(ValueError):
                self.store.read(invalid)

    def test_oversized_actor_or_tenant_rejected(self):
        for subject, tenant in (("x" * 256, SCOPE.tenant),
                                (SCOPE.subject, "x" * 129)):
            invalid = ReadScope(SCOPE.issuer, SCOPE.audience, subject,
                                tenant, SCOPE.run_id, SCOPE.incident_id,
                                SCOPE.context_sha256)
            with self.assertRaises(ValueError):
                self.store.grant(invalid, int(time.time()) + 600)

    def test_restart_reuses_durable_file(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            filename = str(Path(folder) / "grants.sqlite")
            first = sqlite3.connect(filename)
            ledger = ReadGrantStore(first)
            ledger.initialize()
            ledger.grant(SCOPE, int(time.time()) + 600)
            first.close()
            second = sqlite3.connect(filename)
            try:
                self.assertIsNotNone(ReadGrantStore(second).read(SCOPE))
            finally:
                second.close()


if __name__ == "__main__":
    unittest.main()
