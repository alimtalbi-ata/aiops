"""Real RSA fixture sessions; independent permission reader simulated."""
from dataclasses import replace
import time
import unittest
from unittest.mock import Mock
import test_e17_identity_binding as donor
RUN = donor.RUN
from portal.e17_decision_permission import DecisionGrant, check_decision_permission


class PermissionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = donor.E17IdentityBindingTests("test_exact_session_and_scope_then_revalidate")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.request = self.fixture.request(self.fixture.login())
        self.resolver = Mock(return_value=self.fixture.scope)
        self.reader = Mock(side_effect=self.grant)

    @staticmethod
    def grant(scope):
        return DecisionGrant(scope, "e17:decide", int(time.time()) + 600, False)

    def check(self):
        return check_decision_permission(self.request, RUN, self.resolver, self.reader)

    def test_exact_named_permission(self):
        scope = self.check()
        self.assertIsNotNone(scope)
        self.assertEqual(scope.subject, "operator-123")
        self.assertEqual(scope.tenant, "ACME")
        self.assertEqual(scope.run_id, RUN)
        self.assertEqual(self.reader.call_count, 2)
        self.assertNotIn("operator-123", repr(scope))
        self.assertFalse(hasattr(scope, "execution_authorized"))

    def test_reader_or_missing_grant_never_qualifies(self):
        for reader in (lambda s: None, lambda s: replace(self.grant(s), permission="incident:read"),
                       lambda s: replace(self.grant(s), revoked=True),
                       lambda s: replace(self.grant(s), expires_at=0)):
            self.reader.side_effect = reader
            self.assertIsNone(self.check())

    def test_other_subject_tenant_run_evidence_or_target_refused(self):
        for field, value in (("subject","other"), ("tenant","OTHER"),
                             ("run_id","RUN-"+"B"*16), ("context_sha256","e"*64),
                             ("target_id","c"*32)):
            self.reader.side_effect = lambda s: replace(self.grant(s), scope=replace(s, **{field:value}))
            self.assertIsNone(self.check())

    def test_revocation_or_context_change_during_lookup(self):
        def revoke(s):
            self.fixture.fixture.client.post("/auth/oidc/logout", headers={"Origin":"https://portal.example.test"})
            return self.grant(s)
        self.reader.side_effect = revoke
        self.assertIsNone(self.check())
        self.request = self.fixture.request(self.fixture.login())
        self.resolver.side_effect = [self.fixture.scope, self.fixture.scope | {"context_sha256":"e"*64}]
        self.reader.side_effect = self.grant
        self.assertIsNone(self.check())

    def test_grant_changed_or_source_unavailable(self):
        count = 0
        def changed(s):
            nonlocal count
            count += 1
            g = self.grant(s)
            return replace(g, revoked=count > 1)
        self.reader.side_effect = changed
        self.assertIsNone(self.check())
        self.reader.side_effect = TimeoutError
        self.assertIsNone(self.check())
