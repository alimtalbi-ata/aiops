"""Private E17 service integration with real persistent grants and fake authority."""
import sqlite3
import time
import unittest

from portal.e17_read_grant_store import ReadGrantStore
from portal.e17_read_scope import ReadOutcome, ReadScope
from portal.e17_authorized_dossier_read import DossierReadState
from portal.e17_read_service import read_e17_dossier

RUN = "RUN-0123456789ABCDEF"
SCOPE = ReadScope("issuer", "audience", "actor", "tenant-a", RUN,
                  "INC-CI-INGEST-" + "a" * 32, "b" * 64)


class ReadServiceTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.grants = ReadGrantStore(self.db)
        self.grants.initialize()

    def tearDown(self):
        self.db.close()

    def service(self, *, checker=None, reader=None):
        def check(req, rid, resolver, grant_reader):
            if checker:
                return checker(req, rid, resolver, grant_reader)
            grant = grant_reader(SCOPE)
            if grant is None or grant.revoked or grant.expires_at <= int(time.time()):
                return ReadOutcome.DENIED, None
            return ReadOutcome.ALLOWED, SCOPE
        return read_e17_dossier(
            object(), RUN, resolve_scope=lambda rid: SCOPE,
            grant_store=self.grants,
            read_owner_bound=reader or (lambda scope: {
                "scope": scope, "dossier": {"status": "OBSERVED"}}),
            check_permission=check,
        )

    def test_absent_grant_denies_without_reader(self):
        result = self.service(reader=lambda scope: self.fail("reader called"))
        self.assertEqual(result.state, DossierReadState.DENIED)

    def test_explicit_grant_allows_owner_bound_read(self):
        self.grants.grant(SCOPE, int(time.time()) + 600)
        result = self.service()
        self.assertEqual(result.state, DossierReadState.ALLOWED)
        self.assertEqual(result.data, {"status": "OBSERVED"})

    def test_revoke_during_read_denies_projection(self):
        self.grants.grant(SCOPE, int(time.time()) + 600)
        def revoke(scope):
            self.grants.revoke(scope)
            return {"scope": scope, "dossier": {"secret": "not returned"}}
        result = self.service(reader=revoke)
        self.assertEqual(result.state, DossierReadState.DENIED)
        self.assertIsNone(result.data)

    def test_reader_wrong_tenant_denies(self):
        self.grants.grant(SCOPE, int(time.time()) + 600)
        foreign = ReadScope(SCOPE.issuer, SCOPE.audience, SCOPE.subject,
                            "tenant-b", SCOPE.run_id, SCOPE.incident_id,
                            SCOPE.context_sha256)
        result = self.service(reader=lambda scope: {
            "scope": foreign, "dossier": {"secret": "not returned"}})
        self.assertEqual(result.state, DossierReadState.DENIED)

    def test_missing_authority_is_rejected(self):
        with self.assertRaises(ValueError):
            read_e17_dossier(object(), RUN, resolve_scope=None,
                            grant_store=self.grants, read_owner_bound=lambda s: {})


if __name__ == "__main__":
    unittest.main()
