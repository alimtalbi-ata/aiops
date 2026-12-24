"""Real HTTP Core + PostgreSQL 16 integration; no mocks and no production services.

Executed only in the isolated GitHub Actions job with ephemeral PostgreSQL.
The internal credential is CI-only. This is NOT a tenant A/B authorization test.
"""
import os
import unittest
import sys
from pathlib import Path
import threading
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'v3-spike' / 'vertical'))
from http_demo import server as vertical_server

import psycopg
import requests
from psycopg.types.json import Jsonb

BASE = "http://127.0.0.1:1810"
TOKEN = os.environ["AIOPS_INTERNAL_TOKEN"]
DATABASE_URL = os.environ["DATABASE_URL"]


class CoreNocRealIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {
            "DEMO": (True, {}),
            "REPLAY": (True, {}),
            "STORY": (True, {}),
            "LIVE": (True, {}),
            "OBSERVED": (False, {}),
            "TENANT_A": (True, {"metadata": {"ownerTenantId": "PRIVATE-TENANT-A"}}),
            "TENANT_B": (True, {"metadata": {"orgRef": "PRIVATE-TENANT-B"}}),
            "NULL_SCOPE": (True, {"tenant_id": None}),
        }
        with psycopg.connect(DATABASE_URL) as c:
            for suffix, (synthetic, payload) in cls.cases.items():
                mode = suffix if suffix in ("DEMO", "REPLAY", "STORY", "LIVE") else "DEMO"
                c.execute(
                    "insert into aiops.incidents(incident_id,external_id,title,severity,"
                    "state,opened_at,source,synthetic,payload) "
                    "values(%s,%s,%s,'P1','OPEN',now(),'ci',%s,%s)",
                    ("INC-CI-NOC-" + suffix, "CI-NOC-" + suffix,
                     "Ephemeral CI case", synthetic, Jsonb(payload)),
                )
                c.execute(
                    "insert into aiops.runs(run_id,incident_id,mode,scenario_id,"
                    "status,idempotency_key) values(%s,%s,%s,'CI-NOC','CREATED',%s)",
                    ("RUN-CI-NOC-" + suffix, "INC-CI-NOC-" + suffix,
                     mode, "ci-noc-" + suffix),
                )
            c.execute(
                "insert into aiops.runs(run_id,incident_id,mode,scenario_id,"
                "status,idempotency_key) values('RUN-CI-NOC-DANGLING',"
                "'INC-CI-NOC-MISSING','DEMO','CI-NOC','CREATED','ci-noc-dangling')"
            )

    @classmethod
    def tearDownClass(cls):
        with psycopg.connect(DATABASE_URL) as c:
            c.execute("delete from aiops.runs where run_id like 'RUN-CI-NOC-%'")
            c.execute("delete from aiops.incidents where incident_id like 'INC-CI-NOC-%'")

    def read(self, suffix, token=TOKEN):
        headers = {} if token is None else {"Authorization": "Bearer " + token}
        return requests.get(BASE + "/api/noc/runs/RUN-CI-NOC-" + suffix,
                            headers=headers, timeout=3, allow_redirects=False)

    def assert_private_denial(self, response):
        self.assertEqual(response.status_code, 503, response.text)
        self.assertEqual(response.headers.get("cache-control"), "no-store")
        self.assertNotIn("PRIVATE-TENANT", response.text)
        self.assertNotIn("RUN-CI-NOC", response.text)

    def test_v3_vertical_real_core_postgres(self):
        with vertical_server(core_config=(1810, TOKEN, "RUN-CI-NOC-DEMO")) as http:
            thread = threading.Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                url = "http://127.0.0.1:%d/api/v1/core-run" % http.server_port
                response = requests.get(url, timeout=8)
                self.assertEqual(response.status_code, 200, response.text)
                body = response.json()
                self.assertEqual(body["run"]["incident_id"], "INC-CI-NOC-DEMO")
                self.assertEqual(body["policy"], "DENY")
                self.assertEqual(body["rca"], "UNKNOWN")
                self.assertNotIn(TOKEN, response.text)
                http.core_config = (1810, TOKEN, "RUN-CI-NOC-LIVE")
                self.assertEqual(requests.get(url, timeout=8).status_code, 503)
            finally:
                http.shutdown()
                thread.join(5)

    def test_v3_gamma_browser_real_core_postgres(self):
        from playwright.sync_api import sync_playwright, expect
        with vertical_server(core_config=(1810, TOKEN, "RUN-CI-NOC-DEMO")) as http:
            thread = threading.Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(headless=True)
                    try:
                        page = browser.new_page()
                        page.goto("http://127.0.0.1:%d/" % http.server_port)
                        menu = page.locator("header details")
                        if menu.count() and not menu.evaluate("(el) => el.open"):
                            menu.locator("summary").click()
                        expect(page.locator("#load-core")).to_be_visible()
                        page.locator("#load-core").click()
                        expect(page.locator("#core-result")).to_contain_text("INC-CI-NOC-DEMO")
                        expect(page.locator("#core-result")).to_contain_text("RUN-CI-NOC-DEMO")
                        expect(page.locator("#core-result")).to_contain_text("Policy: DENY")
                        http.core_config = (1810, TOKEN, "RUN-CI-NOC-LIVE")
                        page.locator("#load-core").click()
                        expect(page.locator("#core-result")).to_contain_text("UNKNOWN / DENY")
                    finally:
                        browser.close()
            finally:
                http.shutdown()
                thread.join(5)

    def test_dynamic_ingestion_core(self):
        from core_ingest import create_run
        a=dict(id="m1",kind="metric",source="monitor",resource="demo-node",severity="critical",tenant="synthetic-demo",synthetic=True)
        batch=[a,dict(a,id="l1",kind="log")]
        try:
            first=create_run(batch,1810,TOKEN)
            second=create_run(batch,1810,TOKEN)
            self.assertEqual(first,second)
            run=first["core"]["run"]
            self.assertEqual(run["mode"],"DEMO")
            self.assertEqual(run["status"],"CREATED")
            self.assertEqual(first["correlation"]["incidents"][0]["alert_count"],2)
            with psycopg.connect(DATABASE_URL) as db:
                self.assertEqual(db.execute("select count(*) from aiops.runs where incident_id=%s",(run["incident_id"],)).fetchone()[0],1)
            with self.assertRaises(ValueError):
                create_run([dict(a,synthetic=False)],1810,TOKEN)
        finally:
            with psycopg.connect(DATABASE_URL) as db:
                db.execute("delete from aiops.run_events where run_id in (select run_id from aiops.runs where scenario_id='CI-INGEST')")
                db.execute("delete from aiops.run_stage_state where run_id in (select run_id from aiops.runs where scenario_id='CI-INGEST')")
                db.execute("delete from aiops.runs where scenario_id='CI-INGEST'")
                db.execute("delete from aiops.incidents where external_id like 'CI-INGEST-%'")

    def test_persisted_catalogue_auth_scope_and_restart(self):
        # Actual Core/PostgreSQL and GAMMA HTTP relay; a synthetic ingestion
        # through the existing API, plus negative rows in the disposable DB.
        from core_ingest import create_run
        sample=dict(id="catalog-m1",kind="metric",source="monitor",resource="demo-node",
                    severity="critical",tenant="synthetic-demo",synthetic=True)
        foreign_run="RUN-"+"F"*16
        foreign_iid="INC-CI-INGEST-"+"f"*32
        run=None
        try:
            run=create_run([sample,dict(sample,id="catalog-l1",kind="log")],1810,TOKEN)["core"]["run"]
            with psycopg.connect(DATABASE_URL) as c:
                c.execute(
                    "insert into aiops.incidents(incident_id,external_id,title,severity,state,opened_at,source,synthetic,payload) "
                    "values(%s,%s,'Private fixture','P1','OPEN',now(),'ci',true,%s)",
                    (foreign_iid,"CI-INGEST-"+ "f"*32,Jsonb({"metadata":{"ownerTenantId":"PRIVATE-TENANT-CATALOG"}})))
                c.execute("insert into aiops.runs(run_id,incident_id,mode,scenario_id,status,idempotency_key) "
                          "values(%s,%s,'DEMO','CI-CATALOG','CREATED','ci-catalog-foreign')",
                          (foreign_run,foreign_iid))
            url=BASE+"/api/noc/incident-catalog"
            self.assertEqual(requests.get(url,timeout=3).status_code,401)
            self.assertEqual(requests.get(url,headers={"Authorization":"Bearer wrong"},timeout=3).status_code,401)
            result=requests.get(url,headers={"Authorization":"Bearer "+TOKEN},timeout=3)
            self.assertEqual(result.status_code,200,result.text)
            self.assertEqual(result.headers.get("cache-control"),"no-store")
            body=result.json()
            self.assertEqual(body["limit"],50)
            self.assertFalse(body["production_authorized"])
            self.assertFalse(body["tenant_acl_qualified"])
            self.assertEqual(body["operational_decision"],"DENY")
            self.assertIn(run["run_id"],[x["run_id"] for x in body["items"]])
            self.assertNotIn(foreign_run,result.text)
            self.assertNotIn("PRIVATE-TENANT",result.text)
            self.assertNotIn("payload",result.text)
            self.assertNotIn(TOKEN,result.text)
            # Fresh HTTP adapter instance must read the same persisted rows.
            for _ in range(2):
                with vertical_server(core_config=(1810,TOKEN,"RUN-CI-NOC-DEMO")) as http:
                    thread=threading.Thread(target=http.serve_forever,daemon=True)
                    thread.start()
                    try:
                        relay="http://127.0.0.1:%d/api/v1/incident-catalog"%http.server_port
                        response=requests.get(relay,timeout=8)
                        self.assertEqual(response.status_code,200,response.text)
                        self.assertEqual(response.json(),body)
                        self.assertEqual(requests.get(relay,headers={"Origin":"http://foreign.invalid"},timeout=8).status_code,503)
                    finally:
                        http.shutdown()
                        thread.join(5)
        finally:
            with psycopg.connect(DATABASE_URL) as c:
                ids=[foreign_run]+([run["run_id"]] if run is not None else [])
                for rid in ids:
                    c.execute("delete from aiops.run_events where run_id=%s",(rid,))
                    c.execute("delete from aiops.run_stage_state where run_id=%s",(rid,))
                    c.execute("delete from aiops.runs where run_id=%s",(rid,))
                c.execute("delete from aiops.incidents where incident_id=%s",(foreign_iid,))
                if run is not None:
                    c.execute("delete from aiops.incidents where incident_id=%s",(run["incident_id"],))

    def test_actual_postgres_and_core_health(self):
        r = requests.get(BASE + "/health", timeout=3)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["component"], "core")

    def test_synthetic_modes_are_bounded_unattested_reads(self):
        for mode in ("DEMO", "REPLAY", "STORY"):
            with self.subTest(mode=mode):
                r = self.read(mode)
                self.assertEqual(r.status_code, 200, r.text)
                self.assertEqual(r.headers.get("cache-control"), "no-store")
                body = r.json()
                self.assertEqual(body["run"], {
                    "run_id": "RUN-CI-NOC-" + mode,
                    "incident_id": "INC-CI-NOC-" + mode,
                    "mode": mode, "status": "CREATED"})
                self.assertEqual(body["data_classification"], "SYNTHETIC_CANONICAL_RUN")
                self.assertIs(body["runtime_authenticated"], False)
                self.assertIs(body["tenant_acl_qualified"], False)
                self.assertIs(body["live_remediation_authorized"], False)
                self.assertNotIn("payload", r.text)
                self.assertNotIn("idempotency_key", r.text)

    def test_missing_or_invalid_internal_token_is_rejected(self):
        for token in (None, "bad-token", "Bearer " + TOKEN, TOKEN + " extra"):
            with self.subTest(token=token):
                r = self.read("DEMO", token=token)
                self.assertEqual(r.status_code, 401, r.text)
                self.assertEqual(r.headers.get("cache-control"), "no-store")
                self.assertEqual(r.headers.get("www-authenticate"), "Bearer")
                self.assertNotIn("RUN-CI-NOC", r.text)

    def test_live_observed_and_missing_incidents_fail_closed(self):
        for suffix in ("LIVE", "OBSERVED", "DANGLING", "ABSENT", "RUN!BAD"):
            with self.subTest(suffix=suffix):
                self.assert_private_denial(self.read(suffix))

    def test_tenant_a_b_and_null_scope_all_fail_closed(self):
        for suffix in ("TENANT_A", "TENANT_B", "NULL_SCOPE"):
            with self.subTest(suffix=suffix):
                self.assert_private_denial(self.read(suffix))


if __name__ == "__main__":
    unittest.main()
