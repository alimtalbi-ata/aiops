"""Canonical context/owner lookup integration; no OIDC or HTTP dependency."""
import sqlite3
import unittest

from portal.e17_owner_resolver import owner_bound_context
from portal.e17_run_ownership_store import RunOwnershipStore

RUN = "RUN-0123456789ABCDEF"
INC = "INC-CI-INGEST-" + "a"*32
DIGEST = "b"*64
ACTION = {"action": "RESET_LAB_HTTP_DELAY", "resource": "NODE-CI-ROOT",
          "target_id": "c" * 32}
SNAPSHOT = (INC, RUN, ACTION, DIGEST)


class OwnerResolverTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.owners = RunOwnershipStore(self.db)
        self.owners.initialize()

    def tearDown(self):
        self.db.close()

    def resolve(self, snapshot=lambda rid: SNAPSHOT):
        return owner_bound_context(RUN, snapshot=snapshot, owners=self.owners)

    def test_missing_owner_fails_closed(self):
        with self.assertRaises(ValueError):
            self.resolve()

    def test_exact_owner_returns_server_context(self):
        self.owners.record(RUN, INC, "tenant-a", DIGEST)
        result = self.resolve()
        self.assertEqual(result["tenant_id"], "tenant-a")
        self.assertEqual(result["context_sha256"], DIGEST)

    def test_changed_digest_denies(self):
        self.owners.record(RUN, INC, "tenant-a", DIGEST)
        with self.assertRaises(ValueError):
            self.resolve(lambda rid: (INC, RUN, ACTION, "c"*64))

    def test_changed_context_between_reads_denies(self):
        self.owners.record(RUN, INC, "tenant-a", DIGEST)
        calls = iter((SNAPSHOT, (INC, RUN, dict(ACTION, target_id="d"*32), DIGEST)))
        with self.assertRaises(ValueError):
            self.resolve(lambda rid: next(calls))

    def test_wrong_run_snapshot_denies(self):
        self.owners.record(RUN, INC, "tenant-a", DIGEST)
        with self.assertRaises(ValueError):
            self.resolve(lambda rid: (INC, "RUN-FFFFFFFFFFFFFFFF", ACTION, DIGEST))

    def test_invalid_action_type_denies(self):
        self.owners.record(RUN, INC, "tenant-a", DIGEST)
        with self.assertRaises(ValueError):
            self.resolve(lambda rid: (INC, RUN, {"action": "fake"}, DIGEST))

    def test_plain_action_label_is_not_a_scoped_target(self):
        self.owners.record(RUN, INC, "tenant-a", DIGEST)
        with self.assertRaises(ValueError):
            self.resolve(lambda rid: (INC, RUN, "read-only-action", DIGEST))

    def test_reused_action_mutated_between_reads_denies(self):
        self.owners.record(RUN, INC, "tenant-a", DIGEST)
        action = dict(ACTION)
        targets = iter(("c" * 32, "d" * 32))

        def snapshot(rid):
            action["target_id"] = next(targets)
            return INC, rid, action, DIGEST

        with self.assertRaises(ValueError):
            self.resolve(snapshot)

    def test_invalid_context_digest_type_denies(self):
        self.owners.record(RUN, INC, "tenant-a", DIGEST)
        with self.assertRaises(ValueError):
            self.resolve(lambda rid: (INC, RUN, ACTION, b"b"*64))

    def test_missing_trusted_snapshot_denies(self):
        with self.assertRaises(ValueError):
            owner_bound_context(RUN, snapshot=None, owners=self.owners)


if __name__ == "__main__":
    unittest.main()
