"""ASGI + signed test issuer session + real PostgreSQL + durable SQLite.

The test explicitly scripts one fixture decision. No human, Worker, network
listener, proxy effect or approval in the user's LAB is involved.
"""
from contextlib import closing
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from enterprise_clock import EnterpriseClock
from hitl_demo import DurableApprovalGate
from portal import oidc_session
from portal.e33_decision_permission import PROFILE, digest
from portal.e33_named_operator_app import PATH, compose_private_e33_decision_app
from shared.db import db
import test_portal_oidc_session as donor

DB = "aiops_e33_gamma_ci"
ORIGIN = "https://portal.example.test"
RUN = "RUN-" + "A" * 16
EXT = "N8N-LAB-VCENTER_API_DOWN-CHECK1"
INC = "INC-" + EXT


class E33GammaNativeFixture(unittest.TestCase):
    def test_signed_fixture_session_native_grant_and_durable_decision_only(self):
        self.assertEqual(os.getenv("GITHUB_ACTIONS"), "true")
        self.assertEqual(os.getenv("RUNNER_ENVIRONMENT"), "github-hosted")
        self.assertEqual(os.getenv("DATABASE_URL"), "postgresql:///" + DB)
        with db() as c:
            self.assertEqual(c.execute("select current_database()").fetchone(), (DB,))
            self.assertEqual(c.execute("select count(*) from aiops.e33_lab_decision_grants").fetchone(), (0,))
            c.execute("""INSERT INTO aiops.incidents
                (incident_id,external_id,title,severity,state,opened_at,source,synthetic,payload)
                VALUES (%s,%s,'synthetic CI','P3','OPEN',now(),'n8n-lab',true,
                       '{"tenant":"synthetic-demo","family":"VCENTER_API_DOWN","event_id":"CHECK1"}')""",
                      (INC, EXT))
            c.execute("""INSERT INTO aiops.runs
                (run_id,incident_id,mode,scenario_id,status,idempotency_key)
                VALUES (%s,%s,'DEMO','N8N-SYNTHETIC-INTAKE','CREATED',%s)""", (RUN, INC, EXT))
        signer = donor.PortalOIDCCallbackTests("test_login_pkce_nonce_state_and_secure_cookie")
        signer.setUp()
        self.addCleanup(signer.tearDown)
        target = "a"*32
        plan = {"classification":"N8N_ENTERPRISE_PROXY_PRIVATE_PREFLIGHT_ONLY",
                "profile": PROFILE, "run_id":RUN, "incident_id":INC, "target_id":target,
                "review_record_sha256":"b"*64, "action_authorized":False,
                "production_authorized":False, "operational_decision":"DENY",
                "deadline_monotonic_ns":time.monotonic_ns()+45*10**9,
                "lab_action":{"action":"RESTORE_LAB_HTTP_MANAGEMENT_PROXY","target_id":target,
                              "resource":"NODE-CI-ENT-ESXI-PAR"}}
        rid = "N8N-" + digest([RUN, plan["review_record_sha256"]])[:32]
        plan_sha = digest(plan)

        def own_plan(review):
            if review != rid:
                raise ValueError("foreign fixture review")
            return dict(plan)

        with (tempfile.TemporaryDirectory(prefix="e33-gamma-ci-") as work,
              patch.dict(os.environ, {"AIOPS_PORTAL_OIDC_TENANT_GROUP_MAP_JSON":
                                       json.dumps({"acme-tenant":"synthetic-demo"})})):
            clock = EnterpriseClock(Path(work))
            gate = DurableApprovalGate(clock, require_named=True)
            app = compose_private_e33_decision_app(gate, rid, own_plan, enabled=True)
            with TestClient(app, base_url=ORIGIN, follow_redirects=False) as client:
                self.assertEqual(client.get(PATH).status_code, 403)
                login = client.get("/auth/oidc/login")
                self.assertEqual(login.status_code, 303)
                state = parse_qs(urlsplit(login.headers["location"]).query)
                with patch.object(oidc_session, "_exchange", return_value=signer.signed_token(state["nonce"][0])):
                    self.assertEqual(client.get("/auth/oidc/callback",
                                               params={"code":"fixture-code", "state":state["state"][0]}).status_code, 303)
                self.assertEqual(client.get(PATH).status_code, 403)
                with db() as c:
                    c.execute("""INSERT INTO aiops.e33_lab_decision_grants
                        (run_id,incident_id,tenant_id,issuer,audience,subject,review_id,target_id,plan_sha256,
                         permission,expires_at,revoked)
                        VALUES (%s,%s,'synthetic-demo',%s,%s,'operator-123',%s,%s,%s,'e33:decide',
                                floor(extract(epoch FROM clock_timestamp()))::bigint+3600,false)""",
                        (RUN, INC, signer.config["AIOPS_PORTAL_OIDC_ISSUER"],
                         signer.config["AIOPS_PORTAL_OIDC_AUDIENCE"], rid, target, plan_sha))
                page = client.get(PATH)
                self.assertEqual(page.status_code, 200)
                self.assertIn(RUN, page.text)
                self.assertIn(target, page.text)
                self.assertNotIn("operator-123", page.text)
                form = {"plan_sha256":plan_sha,"approved":"yes"}
                self.assertEqual(client.post(PATH,data=form,headers={"Origin":"https://foreign.example.test"}).status_code,403)
                self.assertEqual(client.post(PATH,data={**form,"plan_sha256":"c"*64},headers={"Origin":ORIGIN}).status_code,403)
                with db() as c:
                    c.execute("UPDATE aiops.e33_lab_decision_grants SET revoked=true WHERE run_id=%s", (RUN,))
                self.assertEqual(client.post(PATH,data=form,headers={"Origin":ORIGIN}).status_code,403)
                with closing(clock.connect()) as c:
                    self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='hitl_n8n_named_decisions'").fetchone())
                with db() as c:
                    c.execute("UPDATE aiops.e33_lab_decision_grants SET revoked=false WHERE run_id=%s", (RUN,))
                response = client.post(PATH,data=form,headers={"Origin":ORIGIN})
                self.assertEqual(response.status_code,200)
                r = response.json()
                self.assertEqual(r["decision"],"APPROVED_LAB_ONLY")
                self.assertIs(r["execution_submitted"],False)
                self.assertIs(r["production_authorized"],False)
                self.assertNotIn("operator-123",response.text)
                self.assertEqual(client.post(PATH,data=form,headers={"Origin":ORIGIN}).status_code,403)
                with closing(clock.connect()) as c:
                    rec, receipt_hash = c.execute("SELECT payload,payload_hash FROM hitl_n8n_named_decisions WHERE run_id=?",(RUN,)).fetchone()
                    self.assertEqual(receipt_hash,r["receipt_sha256"])
                    self.assertEqual(json.loads(rec)["run_id"],RUN)
                    self.assertEqual(c.execute("SELECT count(*) FROM hitl_n8n_named_decisions").fetchone(),(1,))
            with db() as c:
                self.assertEqual(c.execute("SELECT count(*) FROM aiops.execution_receipts").fetchone(),(0,))
                self.assertEqual(c.execute("SELECT count(*) FROM aiops.gates").fetchone(),(0,))
