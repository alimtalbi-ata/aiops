"""Focused negative tests for the private owner-bound E17 dossier read."""
import unittest
from unittest.mock import patch

from portal.e17_read_permission import ReadOutcome, ReadScope
from portal.e17_authorized_dossier_read import (
    DossierReadState, read_dossier_checked,
)

RUN = "RUN-0123456789ABCDEF"
SCOPE = ReadScope("issuer", "audience", "actor", "tenant-a", RUN,
                  "INC-CI-INGEST-" + "a" * 32, "b" * 64)


class AuthorizedDossierReadTests(unittest.TestCase):
    def call(self, decisions, reader=None):
        calls = iter(decisions)
        return read_dossier_checked(
            object(), RUN, lambda request, run_id: next(calls),
            reader or (lambda scope: {"scope": scope, "dossier": {"state": "READ_ONLY"}}),
        )

    def test_allowed_exact_owner_scope(self):
        result = self.call([(ReadOutcome.ALLOWED, SCOPE)] * 2)
        self.assertEqual(result.state, DossierReadState.ALLOWED)
        self.assertEqual(result.data, {"state": "READ_ONLY"})

    def test_foreign_tenant_denied_before_data_read(self):
        with patch("builtins.print"):
            result = self.call([(ReadOutcome.DENIED, None)],
                               lambda scope: self.fail("reader must not run"))
        self.assertEqual(result.state, DossierReadState.DENIED)
        self.assertIsNone(result.data)

    def test_revocation_between_checks_denies_data(self):
        result = self.call([(ReadOutcome.ALLOWED, SCOPE), (ReadOutcome.DENIED, None)])
        self.assertEqual(result.state, DossierReadState.DENIED)
        self.assertIsNone(result.data)

    def test_changed_context_denies_data(self):
        other = ReadScope("issuer", "audience", "actor", "tenant-a", RUN,
                          SCOPE.incident_id, "c" * 64)
        result = self.call([(ReadOutcome.ALLOWED, SCOPE), (ReadOutcome.ALLOWED, other)])
        self.assertEqual(result.state, DossierReadState.DENIED)

    def test_owner_scope_mismatch_denies_data(self):
        foreign = ReadScope("issuer", "audience", "actor", "tenant-b", RUN,
                            SCOPE.incident_id, SCOPE.context_sha256)
        result = self.call([(ReadOutcome.ALLOWED, SCOPE)] * 2,
                           lambda scope: {"scope": foreign, "dossier": {"secret": 1}})
        self.assertEqual(result.state, DossierReadState.DENIED)

    def test_reader_failure_unavailable(self):
        def fail(scope):
            raise OSError("db down")
        result = self.call([(ReadOutcome.ALLOWED, SCOPE)], fail)
        self.assertEqual(result.state, DossierReadState.UNAVAILABLE)

    def test_unavailable_grant_denies_data(self):
        result = self.call([(ReadOutcome.UNAVAILABLE, None)],
                           lambda scope: self.fail("reader must not run"))
        self.assertEqual(result.state, DossierReadState.UNAVAILABLE)


if __name__ == "__main__":
    unittest.main()
