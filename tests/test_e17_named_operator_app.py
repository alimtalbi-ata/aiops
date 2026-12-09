"""Actual owner, signed fixture session, PG/SQLite and ASGI command boundary.

No TLS listener, external IdP or Worker network traffic in this test.
"""
from dataclasses import replace
from unittest.mock import patch
import unittest
from fastapi.testclient import TestClient
import test_e17_named_owner as donor
from portal.e17_named_operator_app import compose_operator_app
from shared.db import db
from portal import oidc_session

ORIGIN="https://portal.example.test"
PREFIX="/api/v1/e17/operator/"


class NamedOperatorTests(unittest.TestCase):
    def setUp(self):
        self.f=donor.NamedOwnerTests("test_owner_composition_submits_and_recovers_exact_episode")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        policy=patch("portal.e17_named_owner.simulation_decision",return_value=self.f.n.fixture.policy)
        policy.start()
        self.addCleanup(policy.stop)
        self.episode=self.f.compose()
        self.f.n.scope=replace(self.f.n.scope,target_id=self.episode.target_id)
        self.client=TestClient(compose_operator_app(self.episode),base_url=ORIGIN,follow_redirects=False)
        self.addCleanup(self.client.close)
        self.data={"run_id":self.episode.run_id}
        self.headers={"Origin":ORIGIN}

    def login(self):
        from urllib.parse import parse_qs,urlsplit
        reply=self.client.get("/auth/oidc/login")
        self.assertEqual(reply.status_code,303)
        query=parse_qs(urlsplit(reply.headers["location"]).query)
        # Reuse the donor signing key; only token exchange is simulated.
        signer=self.f.n.fixture.identity.fixture
        with patch.object(oidc_session,"_exchange",return_value=signer.signed_token(query["nonce"][0])):
            response=self.client.get("/auth/oidc/callback",params={"state":query["state"][0],"code":"fixture-code"})
        self.assertEqual(response.status_code,303)

    def send(self,cmd,data=None,headers=None):
        return self.client.post(PREFIX+cmd,json=self.data if data is None else data,
                                headers=self.headers if headers is None else headers)

    def test_signed_session_and_explicit_grant_reaches_named_owner(self):
        self.assertEqual(self.send("request").status_code,401)
        self.login()
        self.assertEqual(self.send("request").status_code,409)
        self.f.n.grant()
        key=self.send("request").json()["request_id"]
        response=self.send("decide",{**self.data,"request_id":key,"approved":True})
        self.assertEqual(response.status_code,200)
        approval=response.json()
        self.assertEqual(approval["decision"],"SIMULATE_ONLY")
        self.assertNotIn("named_actor",approval)
        self.assertNotIn("operator-123",response.text)
        self.assertEqual(response.headers["cache-control"],"no-store")
        self.assertEqual(self.client.post("/auth/oidc/logout",headers=self.headers).status_code,204)
        self.assertEqual(self.send("submit",{**self.data,**{k:approval[k] for k in ("receipt_id","receipt_sha256")}}).status_code,401)
        self.f.post.assert_not_called()

    def test_origin_foreign_run_schema_and_revocation(self):
        self.login()
        self.f.n.grant()
        for headers in ({},{"Origin":"https://foreign.example.test"},
                        {"Origin":ORIGIN,"X-Forwarded-Host":"portal.example.test"}):
            self.assertEqual(self.send("request",headers=headers).status_code,403)
        self.assertEqual(self.send("request",{**self.data,"tenant":"ACME"}).status_code,400)
        self.assertEqual(self.send("request",{"run_id":"RUN-"+"0"*16}).status_code,409)
        key=self.send("request").json()["request_id"]
        with db() as c:
            c.execute("UPDATE aiops.e17_lab_decision_grants SET revoked=true")
        self.assertEqual(self.send("decide",{**self.data,"request_id":key,"approved":True}).status_code,409)
        self.f.post.assert_not_called()
