"""GET-only E17 private landing test with synthetic RSA identity and no commands."""
from dataclasses import dataclass
import importlib.util
import sys
import time
import types
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import test_portal_oidc_session as donor
import unittest

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://portal.example.test"
RUN = "RUN-AAAAAAAAAAAAAAAA"
INCIDENT = "INC-CI-INGEST-" + "a" * 32


def no_command(*args, **kwargs):
    raise AssertionError("GET-only diagnostic touched a command collaborator")


def private_app(resolve=None, command=None, decision_grant=None):
    class NamedDecision:
        def __init__(self):
            self.resolve = resolve
            self.read_grant = decision_grant
            self.request = self.decide = self.submit = command

    class NamedEpisode:
        run_id = RUN
        incident_id = INCIDENT
        decision = NamedDecision()

    def stub(name, **values):
        return types.SimpleNamespace(__name__=name, **values)

    stubs = {
        "portal.e17_named_decision": stub("portal.e17_named_decision", NamedDecision=NamedDecision),
        "portal.e17_named_owner": stub("portal.e17_named_owner", NamedEpisode=NamedEpisode),
        "e17_operator_http": stub(
            "e17_operator_http", PREFIX="/api/v1/e17/operator/", ROUTES=(),
            _unique=no_command, _receipt=no_command, _project=no_command,
        ),
    }
    spec = importlib.util.spec_from_file_location(
        "_e17_private_landing_diagnostic", ROOT / "app/portal/e17_named_operator_app.py"
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, stubs):
        spec.loader.exec_module(module)
    return module.compose_operator_app(NamedEpisode())


def require(actual, expected, label):
    if actual != expected:
        raise AssertionError(f"{label}: expected {expected!r}, got {actual!r}")


def test_private_landing_has_no_implicit_authority():
    owner = donor.PortalOIDCCallbackTests("test_login_pkce_nonce_state_and_secure_cookie")
    owner.setUp()
    owner.client.close()
    try:
        app = private_app()
        owner.client = TestClient(app, base_url=ORIGIN, follow_redirects=False)
        require(owner.client.get("/api/portal/session").status_code, 401, "anonymous session")
        anon = owner.client.get("/")
        require(anon.status_code, 401, "anonymous landing")
        require('href="/auth/oidc/login"' in anon.text, True, "login link")
        with TestClient(app, base_url="http://portal.example.test") as http:
            require(http.get("/auth/oidc/login").status_code, 403, "unencrypted ingress")
        require(owner.client.get("/auth/oidc/login", headers={"X-Forwarded-Proto":"https"}).status_code,
                403, "forwarded ingress")
        _, query = owner.login()
        reply, exchange = owner.callback(query)
        require(reply.status_code, 303, "signed fixture callback")
        require(reply.headers.get("location"), "/", "landing redirect")
        require(exchange.call_count, 1, "fixture exchange")
        session = owner.client.get("/api/portal/session")
        require((session.status_code,session.json().get("reason")),
                (503,"TENANT_ACL_NOT_QUALIFIED"), "session is not an entitlement")
        landing = owner.client.get(reply.headers["location"])
        require(landing.status_code, 200, "authenticated landing")
        require(landing.headers.get("cache-control"), "no-store", "private cache")
        require("form-action 'none'" in landing.headers.get("content-security-policy", ""),
                True, "browser form ban")
        require("Session reconnue" in landing.text, True, "session explanation")
        for marker in ("<form", "<script", "operator-123", "ACME", "/api/v1/e17/operator/"):
            require(marker in landing.text, False, "no command or business data: " + marker)
        print("PASS E17 GET landing: anonymous 401, callback 303, page 200, "
              "business ACL still denied, no business commands or data")
    finally:
        owner.tearDown()


class PrivateLandingTests(unittest.TestCase):
    def test_read_only_arrival(self):
        test_private_landing_has_no_implicit_authority()

    def test_dossier_checks_explicit_right_after_projection_without_commands(self):
        from portal.e17_read_permission import ReadGrant

        @dataclass(frozen=True)
        class DossierSummary:
            run_id: str
            incident_id: str
            severity: str

        context = {"tenant_id": "ACME", "run_id": RUN, "incident_id": INCIDENT,
                   "mode": "DEMO", "context_sha256": "b" * 64,
                   "lab_action": {"action": "RESET_LAB_HTTP_DELAY",
                                  "resource": "NODE-CI-E17-TEST", "target_id": "0"*32}}
        resolve = Mock(side_effect=lambda run: dict(context))
        command = Mock(side_effect=no_command)
        grant = Mock(return_value=None)
        summary = Mock(return_value=DossierSummary(RUN, INCIDENT, "P1"))
        reader = types.SimpleNamespace(DossierSummary=DossierSummary,
                                       read_grant=grant, read_dossier=summary)
        owner = donor.PortalOIDCCallbackTests("test_login_pkce_nonce_state_and_secure_cookie")
        owner.setUp()
        self.addCleanup(owner.tearDown)
        owner.client.close()
        owner.client = TestClient(private_app(resolve, command), base_url=ORIGIN,
                                  follow_redirects=False)
        with patch.dict(sys.modules, {"portal.e17_core_read_source": reader}):
            self.assertEqual(owner.client.get("/dossier").status_code, 401)
            resolve.assert_not_called()
            _, query = owner.login()
            self.assertEqual(owner.callback(query)[0].status_code, 303)
            self.assertIn('href="/dossier"', owner.client.get("/").text)
            self.assertEqual(owner.client.get("/dossier?run_id=foreign").status_code, 400)
            resolve.assert_not_called()

            def get_valid(scope):
                return ReadGrant(scope, "e17:read", int(time.time()) + 600, False)

            for unauthorized in (None, lambda s: ReadGrant(s, "e17:decide", int(time.time())+600, False)):
                with self.subTest(permission=unauthorized is not None):
                    grant.side_effect = unauthorized
                    r = owner.client.get("/dossier")
                    self.assertEqual(r.status_code, 403)
                    self.assertNotIn(INCIDENT, r.text)
            summary.assert_not_called()

            grant.side_effect = get_valid
            r = owner.client.get("/dossier")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.headers["cache-control"], "no-store")
            self.assertIn("form-action 'none'", r.headers["content-security-policy"])
            for expected in (RUN, INCIDENT, ">P1<", 'href="/decision"'):
                self.assertIn(expected, r.text)
            for absent in ("operator-123", "ACME", "RESET_LAB_HTTP_DELAY", "<form", "<script"):
                self.assertNotIn(absent, r.text)
            self.assertEqual(owner.client.post("/dossier", headers={"Origin": ORIGIN}).status_code, 405)

            def revoked_after_projection(scope):
                grant.side_effect = None
                return DossierSummary(RUN, INCIDENT, "P1")

            def changed_context_after_projection(scope):
                context["context_sha256"] = "c" * 64
                return DossierSummary(RUN, INCIDENT, "P1")

            def signed_out_after_projection(scope):
                with donor.oidc_session._lock:
                    donor.oidc_session._sessions.clear()
                return DossierSummary(RUN, INCIDENT, "P1")

            for projection in (revoked_after_projection, changed_context_after_projection,
                               signed_out_after_projection):
                with self.subTest(case=projection.__name__):
                    grant.side_effect = get_valid
                    summary.side_effect = projection
                    r = owner.client.get("/dossier")
                    self.assertEqual(r.status_code, 403)
                    self.assertNotIn(RUN, r.text)

            _, query = owner.login()
            self.assertEqual(owner.callback(query)[0].status_code, 303)
            grant.side_effect = OSError("database unavailable")
            self.assertEqual(owner.client.get("/dossier").status_code, 503)
        command.assert_not_called()


    def test_decision_entry_requires_explicit_live_grant_and_never_acts(self):
        from portal.e17_decision_permission import DecisionGrant
        from portal.e17_read_permission import ReadGrant

        context = {"tenant_id": "ACME", "run_id": RUN, "incident_id": INCIDENT,
                   "mode": "DEMO", "context_sha256": "b" * 64,
                   "lab_action": {"action": "RESET_LAB_HTTP_DELAY",
                                  "resource": "NODE-CI-E17-TEST", "target_id": "0"*32}}
        resolve = Mock(side_effect=lambda run: dict(context))
        command = Mock(side_effect=no_command)
        grant = Mock(return_value=None)
        read = Mock(return_value=None)
        modules = patch.dict(sys.modules, {"portal.e17_core_read_source":
                                          types.SimpleNamespace(read_grant=read)})
        modules.start()
        self.addCleanup(modules.stop)
        owner = donor.PortalOIDCCallbackTests("test_login_pkce_nonce_state_and_secure_cookie")
        owner.setUp()
        self.addCleanup(owner.tearDown)
        owner.client.close()
        owner.client = TestClient(private_app(resolve, command, grant), base_url=ORIGIN,
                                  follow_redirects=False)
        self.assertEqual(owner.client.get("/decision").status_code, 401)
        resolve.assert_not_called()
        _, query = owner.login()
        self.assertEqual(owner.callback(query)[0].status_code, 303)
        self.assertEqual(owner.client.get("/decision?run_id=foreign").status_code, 400)
        resolve.assert_not_called()

        expiry = int(time.time()) + 600

        def allowed(scope):
            return DecisionGrant(scope, "e17:decide", expiry, False)

        self.assertEqual(owner.client.get("/decision").status_code, 403)
        grant.side_effect = lambda s: DecisionGrant(s, "e17:read", int(time.time()) + 600, False)
        self.assertEqual(owner.client.get("/decision").status_code, 403)
        grant.side_effect = allowed
        r = owner.client.get("/decision")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["cache-control"], "no-store")
        self.assertIn("form-action 'none'", r.headers["content-security-policy"])
        for private in (RUN, INCIDENT, "operator-123", "ACME", "<script", "<form"):
            self.assertNotIn(private, r.text)
        self.assertEqual(owner.client.post("/decision", headers={"Origin": ORIGIN}).status_code, 405)

        # Only the operator with both rights gets controls, exact context
        # and a script whose bytes are authorized by its CSP hash.
        from base64 import b64encode
        from hashlib import sha256
        read.side_effect = lambda scope: ReadGrant(scope, "e17:read", expiry, False)
        panel = owner.client.get("/decision")
        self.assertEqual(panel.status_code, 200)
        for tag in ('id="request" disabled', 'id="approve" disabled',
                    'id="refuse" disabled', 'id="submit" disabled', RUN, INCIDENT,
                    'RESET_LAB_HTTP_DELAY', 'NODE-CI-E17-TEST'):
            self.assertIn(tag, panel.text)
        js = panel.text.split("<script>", 1)[1].split("</script>", 1)[0].encode("utf-8")
        digest = b64encode(sha256(js).digest()).decode("ascii")
        policy = panel.headers["content-security-policy"]
        self.assertIn("script-src 'sha256-" + digest + "'", policy)
        self.assertIn("connect-src 'self'", policy)
        self.assertNotIn("unsafe-inline", policy)
        self.assertNotIn("operator-123", panel.text)

        answers = iter((allowed, lambda scope: None))
        grant.side_effect = lambda scope: next(answers)(scope)
        self.assertEqual(owner.client.get("/decision").status_code, 403)
        grant.side_effect = allowed
        context["incident_id"] = "INC-CI-INGEST-" + "c" * 32
        self.assertEqual(owner.client.get("/decision").status_code, 403)
        command.assert_not_called()


if __name__ == "__main__":
    unittest.main()
