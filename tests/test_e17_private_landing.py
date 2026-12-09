"""GET-only E17 private landing test with synthetic RSA identity and no commands."""
import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import test_portal_oidc_session as donor
import unittest

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://portal.example.test"


def no_command(*args, **kwargs):
    raise AssertionError("GET-only diagnostic touched a command collaborator")


def private_app():
    class NamedDecision:
        pass

    class NamedEpisode:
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


if __name__ == "__main__":
    unittest.main()
