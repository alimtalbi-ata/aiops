"""Private cross-component E17 read tests with real SQLite ownership and grants.

OIDC is deliberately replaced with a fake permission checker; this suite
does not qualify authenticated Enterprise HTTP or trusted provisioning.
"""
import sqlite3
import time
import unittest

from portal.e17_owner_resolver import owner_bound_context
from portal.e17_run_ownership_store import RunOwnershipStore
from portal.e17_read_grant_store import ReadGrantStore
from portal.e17_read_scope import ReadOutcome, ReadScope
from portal.e17_read_service import read_e17_dossier
from portal.e17_authorized_dossier_read import DossierReadState

RUN = "RUN-0123456789ABCDEF"
INC = "INC-CI-INGEST-" + "a" * 32
DIGEST = "b" * 64
ACTOR = ("issuer", "audience", "actor")
ACTION = {"action": "RESET_LAB_HTTP_DELAY", "resource": "NODE-CI-ROOT",
          "target_id": "c" * 32}
SNAPSHOT = (INC, RUN, ACTION, DIGEST)


class OwnerReadIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.owners = RunOwnershipStore(self.db)
        self.grants = ReadGrantStore(self.db)
        self.owners.initialize()
        self.grants.initialize()
        self.owners.record(RUN, INC, "tenant-a", DIGEST)
        self.scope = ReadScope(*ACTOR, "tenant-a", RUN, INC, DIGEST)

    def tearDown(self):
        self.db.close()

    def authorize(self, request, run_id, resolver, grant_reader):
        try:
            ctx = resolver(run_id)
        except Exception:
            return ReadOutcome.DENIED, None
        scope = ReadScope(*ACTOR, ctx["tenant_id"], run_id,
                          ctx["incident_id"], ctx["context_sha256"])
        grant = grant_reader(scope)
        if (grant is None or grant.revoked or
                grant.expires_at <= int(time.time())):
            return ReadOutcome.DENIED, None
        return ReadOutcome.ALLOWED, scope

    def read(self, *, snapshot=None, reader=None):
        resolver = lambda rid: owner_bound_context(
            rid, snapshot=snapshot or (lambda run: SNAPSHOT), owners=self.owners)
        return read_e17_dossier(
            object(), RUN, resolve_scope=resolver, grant_store=self.grants,
            read_owner_bound=reader or
            (lambda scope: {"scope": scope, "dossier": {"status": "OBSERVED"}}),
            check_permission=self.authorize)

    def grant(self):
        self.grants.grant(self.scope, int(time.time()) + 600)

    def test_owner_without_grant_denies(self):
        self.assertEqual(self.read().state, DossierReadState.DENIED)

    def test_exact_owner_and_grant_allow(self):
        self.grant()
        result = self.read()
        self.assertEqual(result.state, DossierReadState.ALLOWED)
        self.assertEqual(result.data, {"status": "OBSERVED"})

    def test_changed_canonical_context_denies(self):
        self.grant()
        result = self.read(snapshot=lambda run: (INC, RUN, ACTION, "c"*64))
        self.assertEqual(result.state, DossierReadState.DENIED)

    def test_foreign_tenant_grant_denies(self):
        foreign = ReadScope(*ACTOR, "tenant-b", RUN, INC, DIGEST)
        self.grants.grant(foreign, int(time.time()) + 600)
        self.assertEqual(self.read().state, DossierReadState.DENIED)

    def test_revocation_during_owner_bound_read_denies(self):
        self.grant()
        def revoke(scope):
            self.grants.revoke(scope)
            return {"scope": scope, "dossier": {"secret": "not returned"}}
        result = self.read(reader=revoke)
        self.assertEqual(result.state, DossierReadState.DENIED)
        self.assertIsNone(result.data)

    def test_regrant_after_revocation_still_denies(self):
        self.grant()
        self.grants.revoke(self.scope)
        self.grant()
        self.assertEqual(self.read().state, DossierReadState.DENIED)


if __name__ == "__main__":
    unittest.main()
