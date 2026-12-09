"""Measured E17 ingestion through real private HTTP services and ASGI.

Signed fixture IdP exchange only; no Worker submission or TLS listener.
"""
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock,patch
from urllib.parse import parse_qs,urlsplit
from fastapi.testclient import TestClient
from enterprise_clock import EnterpriseClock
from portal.e17_measured_episode import prepare_measured_episode
import portal.oidc_session as oidc_session
from core.v3_e17_lab_ownership import read_tenant
from shared.db import db
import test_portal_oidc_session as donor


class MeasuredEpisodeTests(unittest.TestCase):
    def test_measured_owned_episode_real_services_and_private_boundary(self):
        if (os.getenv("DATABASE_URL")!="postgresql:///aiops_e17_grants"
                or os.getenv("GITHUB_ACTIONS")!="true"):
            self.fail("dedicated CI database required")
        signer=donor.PortalOIDCCallbackTests("test_real_rsa_callback_identity_only_then_logout_revoke")
        signer.setUp()
        self.addCleanup(signer.tearDown)
        fixture=runpy.run_path(str(Path(__file__).resolve().parents[1]/
                                  "v3-spike/kit/poc-multiasset-observed.py"))
        post=Mock()
        with tempfile.TemporaryDirectory() as tmp:
            clock=EnterpriseClock(Path(tmp).resolve())
            with prepare_measured_episode(fixture=fixture,clock=clock,tenant="ACME",
                    token=os.environ["AIOPS_INTERNAL_TOKEN"],core_port=1810,twin_port=1811,
                    evidence_port=1815,policy_port=1813,post=post) as live:
                episode=live.episode
                rid=episode.run_id
                self.assertEqual(read_tenant(episode.incident_id,rid),"ACME")
                self.assertEqual(len(live.evidence),4)
                self.assertEqual(len(live.target.records),10)
                self.assertEqual(live.target.delay,fixture["CONFIGS"][0][-1])
                with db() as c:
                    self.assertEqual(c.execute("SELECT state,decision FROM aiops.gates WHERE run_id=%s AND stage='POLICY'",(rid,)).fetchone(),("PASS","SIMULATE"))
                    self.assertEqual(c.execute("SELECT count(*) FROM aiops.e17_lab_decision_grants WHERE run_id=%s",(rid,)).fetchone(),(0,))
                with TestClient(live.operator_app,base_url="https://portal.example.test",
                                follow_redirects=False) as client:
                    origin={"Origin":"https://portal.example.test"}
                    path="/api/v1/e17/operator/request"
                    body={"run_id":rid}
                    self.assertEqual(client.post(path,json=body,headers=origin).status_code,401)
                    login=client.get("/auth/oidc/login")
                    query=parse_qs(urlsplit(login.headers["location"]).query)
                    with patch.object(oidc_session,"_exchange",return_value=signer.signed_token(query["nonce"][0])):
                        callback=client.get("/auth/oidc/callback",params={"state":query["state"][0],"code":"fixture-code"})
                    self.assertEqual(callback.status_code,303)
                    # Identity alone is not a permission.
                    self.assertEqual(client.post(path,json=body,headers=origin).status_code,409)
                self.assertIsNone(live.target._result)
                post.assert_not_called()
            self.assertEqual(live.target.socket.fileno(),-1)
