"""Reuse the actual RSA-signed fixture session; no commands or external IdP."""
import unittest
from unittest.mock import Mock
from starlette.requests import Request
import test_portal_oidc_session as donor
from portal.e17_identity_binding import bind, revalidate, scoped_resolver
from e17_scoped_submission import ScopedSubmission
from hitl_demo import DurableApprovalGate

RUN = "RUN-" + "A" * 16


class E17IdentityBindingTests(unittest.TestCase):
    def setUp(self):
        self.fixture = donor.PortalOIDCCallbackTests("test_real_rsa_callback_identity_only_then_logout_revoke")
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.scope = {
            "tenant_id": "ACME", "run_id": RUN, "context_sha256": "d" * 64,
            "incident_id": "INC-CI-INGEST-" + "a" * 32, "mode": "DEMO",
            "lab_action": {"action": "RESET_LAB_HTTP_DELAY",
                           "resource": "NODE-CI-ROOT", "target_id": "b" * 32},
        }

    def request(self, *cookies):
        headers = [(b"cookie", c.encode("ascii")) for c in cookies]
        headers += [(b"x-actor-id", b"forged"), (b"x-tenant-id", b"OTHER")]
        return Request({"type": "http", "headers": headers})

    def login(self):
        _, query = self.fixture.login()
        response, _ = self.fixture.callback(query)
        self.assertEqual(response.status_code, 303)
        value = self.fixture.client.cookies.get("__Host-aiops_portal_session")
        return "__Host-aiops_portal_session=" + value

    def test_exact_session_and_scope_then_revalidate(self):
        request = self.request(self.login())
        resolver = Mock(return_value=self.scope)
        result = bind(request, RUN, resolver)
        self.assertIsNotNone(result)
        self.assertEqual(result.run_id, RUN)
        self.assertEqual(result.target_id, "b" * 32)
        self.assertTrue(revalidate(request, result, resolver))
        self.assertNotIn("operator-123", repr(result))
        self.assertFalse(hasattr(result, "authorized"))

    def test_no_session_and_ambiguous_cookie_never_resolve_scope(self):
        resolver = Mock(return_value=self.scope)
        self.assertIsNone(bind(self.request(), RUN, resolver))
        cookie = self.login()
        self.assertIsNone(bind(self.request(cookie, cookie), RUN, resolver))
        resolver.assert_not_called()

    def test_foreign_tenant_run_and_live_mode_rejected(self):
        request = self.request(self.login())
        for delta in ({"tenant_id": "OTHER"}, {"run_id": "RUN-" + "B" * 16},
                      {"mode": "LIVE"}, {"lab_action": None}, {"context_sha256": "bad"}):
            with self.subTest(delta=delta):
                self.assertIsNone(bind(request, RUN, lambda _: self.scope | delta))

    def test_changed_target_and_revocation_invalidate_binding(self):
        request = self.request(self.login())
        resolver = Mock(return_value=self.scope)
        result = bind(request, RUN, resolver)
        self.assertIsNotNone(result)
        resolver.return_value = self.scope | {"lab_action": self.scope["lab_action"] | {"target_id": "c" * 32}}
        self.assertFalse(revalidate(request, result, resolver))
        resolver.return_value = self.scope | {"context_sha256": "e" * 64}
        self.assertFalse(revalidate(request, result, resolver))
        resolver.return_value = self.scope
        self.fixture.client.post("/auth/oidc/logout", headers={"Origin": "https://portal.example.test"})
        self.assertFalse(revalidate(request, result, resolver))

    def test_revocation_during_resolution_and_resolver_failure(self):
        request = self.request(self.login())
        def revoke(_):
            self.fixture.client.post("/auth/oidc/logout", headers={"Origin": "https://portal.example.test"})
            return self.scope
        self.assertIsNone(bind(request, RUN, revoke))
        request = self.request(self.login())
        self.assertIsNone(bind(request, RUN, Mock(side_effect=TimeoutError)))


    def test_scoped_owner_read_only_context_and_independent_tenant(self):
        request = self.request(self.login())
        clock = object()
        gate = Mock(clock=clock)
        gate.action_scope.side_effect = DurableApprovalGate.action_scope
        gate.binding.return_value = "d" * 64
        journal, policy, post = Mock(clock=clock), Mock(), Mock()
        lookup = Mock(return_value={
            "run_id": RUN, "incident_id": self.scope["incident_id"],
            "mode": "DEMO", "evidence": [{"fixture": True}],
            "lab_action": self.scope["lab_action"],
        })
        scoped = ScopedSubmission(gate, journal, lookup, policy, post)
        ownership = Mock(return_value="ACME")
        resolver = scoped_resolver(scoped, ownership)
        result = bind(request, RUN, resolver)
        self.assertIsNotNone(result)
        self.assertEqual(result.context_sha256, "d" * 64)
        ownership.assert_called_once_with(self.scope["incident_id"], RUN)
        self.assertEqual(lookup.call_count, 2)
        gate.binding.return_value = "e" * 64
        self.assertFalse(revalidate(request, result, resolver))
        ownership.return_value = None
        self.assertIsNone(bind(request, RUN, resolver))
        ownership.return_value = "OTHER"
        self.assertIsNone(bind(request, RUN, resolver))
        ownership.return_value = "ACME"
        gate.binding.side_effect = ["d" * 64, "e" * 64]
        self.assertIsNone(bind(request, RUN, resolver))
        policy.assert_not_called()
        post.assert_not_called()
        gate.request.assert_not_called()
        gate.decide.assert_not_called()
        self.assertEqual(journal.mock_calls, [])
