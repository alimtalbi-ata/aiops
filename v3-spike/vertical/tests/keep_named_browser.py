"""Browser UI qualification with synthetic identity and real PostgreSQL catalogue, not OIDC qualification."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright, expect
from portal.keep_named_operator_app import compose_operator_app
from keep_connector_repository import replace_catalog, read_catalog
from portal.keep_connector_permission import Scope
from shared.db import db
import time
import os
import subprocess
import httpx
import tempfile
from keep_atomic_queue import initialize,migrate_lifecycle
journal=tempfile.TemporaryDirectory()
store=Path(journal.name)/"queue.db"
initialize(store)
migrate_lifecycle(store)
from keep_atomic_queue import enqueue
from keep_replay import normalize_native_delivery
from datetime import datetime, timezone
now=datetime.now(timezone.utc)
envelope,evidence=normalize_native_delivery({"fingerprint":"browser123"},{"name":"CPU","status":"firing","severity":"critical"},tenant="KEEPUI",instance="graf01",ci="node01",domain="system",delivery_id="browser01",at=now.strftime("%Y-%m-%dT%H:%M:%SZ"),provider_fingerprint="browser123")
enqueue(store,[(envelope,evidence,"graf01")],tenant="KEEPUI",now=now)

out=Path(sys.argv[1])
out.mkdir(parents=True,exist_ok=True)
origin="https://keep.lab.invalid"
actor=SimpleNamespace(issuer="https://lab.invalid/oidc",audience="lab",subject="browser",tenant_id="KEEPUI")
session=SimpleNamespace(identity=actor)
replace_catalog([dict(tenant="KEEPUI",instance="graf01",provider="grafana",secret_ref="secret://KEEPUI/graf01",enabled=False)],tenant="KEEPUI")
with db() as c:
    c.execute("INSERT INTO aiops.keep_connector_lab_grants VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (tenant_id,issuer,audience,subject,permission) DO UPDATE SET revoked=false,expires_at=EXCLUDED.expires_at",("KEEPUI",actor.issuer,actor.audience,actor.subject,"keep:read",int(time.time())+300,False))
    c.execute("INSERT INTO aiops.keep_connector_lab_grants VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (tenant_id,issuer,audience,subject,permission) DO UPDATE SET revoked=false,expires_at=EXCLUDED.expires_at",("KEEPUI",actor.issuer,actor.audience,actor.subject,"keep:configure",int(time.time())+300,False))
process=subprocess.Popen([sys.executable,"-m","portal.keep_lab_server"],env={**os.environ,"AIOPS_KEEP_LAB_TENANT":"KEEPUI","AIOPS_KEEP_LAB_TOKEN":"x"*48})
try:
    for attempt in range(100):
        if process.poll() is not None:
            raise RuntimeError("Keep service exited")
        try:
            if httpx.get("http://127.0.0.1:1819/api/v1/lab/connectors/keep",timeout=1,trust_env=False).status_code==401:
                break
        except httpx.RequestError:
            pass
        time.sleep(.1)
    else:
        raise RuntimeError("Keep service not ready")
    with patch("portal.keep_browser_api._session_from_cookie",return_value=session), patch("portal.keep_connector_permission._session_from_cookie",return_value=session), patch("portal.oidc_session._config",return_value=SimpleNamespace(origin=origin)), patch("portal.keep_browser_api._config",return_value=SimpleNamespace(origin=origin)), patch("portal.oidc_session._session_from_cookie",return_value=session):
        client=TestClient(compose_operator_app(tenant="KEEPUI",token="x"*48,lifecycle_store=store,reference_inventory=[dict(tenant="KEEPUI",instance=i,provider=p,secret_ref="secret://KEEPUI/"+i,enabled=False) for i,p in [("graf01","grafana"),("zbx01","zabbix")]]),base_url=origin)
        with sync_playwright() as p:
            browser=p.chromium.launch()
            page=browser.new_page(viewport={"width":1920,"height":1080})
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            fail_read=[False]
            put_count=[0]
            def route(r):
                path=r.request.url.removeprefix(origin)
                if path!="/api/portal/lab/keep/lifecycle" and not path.startswith("/api/portal/lab/keep/lifecycle/") and path not in ("/","/keep-ui.js","/keep-ui.css","/api/portal/lab/keep","/api/portal/lab/keep/diagnose"):
                    r.abort()
                    return
                if path=="/api/portal/lab/keep" and r.request.method=="GET" and fail_read[0]:
                    r.abort("failed")
                    return
                if r.request.method=="PUT":
                    put_count[0]+=1
                response=client.request(r.request.method,path,headers={"Origin":origin,"If-Match":r.request.headers.get("if-match","")} if r.request.method in ("PUT","POST") else {},content=r.request.post_data if r.request.method in ("PUT","POST") else None)
                if r.request.method in ("PUT","POST") and response.status_code!=200:
                    print("Keep browser HTTP",r.request.method,path,response.status_code,flush=True)
                r.fulfill(status=response.status_code,headers=dict(response.headers),body=response.content)
            page.route("**/*",route)
            page.goto(origin+"/")
            page.locator("#keep-refresh").click()
            expect(page.locator("#keep-items")).to_contain_text("graf01")
            page.locator("#keep-provider").select_option("zabbix")
            page.locator("#keep-instance").fill("zbx01")
            page.locator("#keep-preview").click()
            expect(page.locator("#keep-draft")).to_contain_text("LOCAL_DRAFT")
            expect(page.locator("#keep-draft")).to_contain_text("zbx01")
            page.locator("#keep-add").click()
            page.locator("#keep-diagnose").click()
            expect(page.locator("#keep-diagnostic")).to_contain_text("zbx01")
            expect(page.locator("#keep-diagnostic")).to_contain_text("non testées")
            expect(page.locator("#keep-diagnostic")).not_to_contain_text("secret://")
            assert {x["instance"] for x in read_catalog(tenant="KEEPUI")["items"]}=={"graf01"}
            denied=client.post("/api/portal/lab/keep/diagnose",headers={"Origin":"https://foreign.invalid"},json=[])
            assert denied.status_code==403
            invalid=client.post("/api/portal/lab/keep/diagnose",headers={"Origin":origin},json=[{"provider":"grafana","instance":"unknown"}])
            assert invalid.status_code==400 and "secret://" not in invalid.text
            expect(page.locator("#keep-save")).to_be_disabled()
            page.locator("#keep-confirm").check()
            page.locator("#keep-save").evaluate("(el)=>{el.click();el.click();document.getElementById('keep-refresh').click();}")
            expect(page.locator("#keep-status")).to_contain_text("Enregistré")
            assert put_count[0]==1,put_count
            assert {x["instance"] for x in read_catalog(tenant="KEEPUI")["items"]}=={"graf01","zbx01"}
            page.locator("#keep-refresh").click()
            expect(page.locator("#keep-items")).to_contain_text("zbx01")
            fail_read[0]=True
            page.locator("#keep-refresh").click()
            expect(page.locator("#keep-status")).to_contain_text("Catalogue indisponible")
            expect(page.locator("#keep-save")).to_be_disabled()
            expect(page.locator("#keep-add")).to_be_disabled()
            fail_read[0]=False
            page.locator("#keep-refresh").click()
            expect(page.locator("#keep-items")).to_contain_text("zbx01")
            # A concurrent catalogue writer invalidates the browser's reviewed revision.
            replace_catalog([dict(tenant="KEEPUI",instance="graf01",provider="grafana",secret_ref="secret://KEEPUI/graf01",enabled=False)],tenant="KEEPUI")
            page.locator("#keep-confirm").check()
            page.locator("#keep-save").click()
            expect(page.locator("#keep-status")).to_contain_text("Catalogue modifié")
            expect(page.locator("#keep-save")).to_be_disabled()
            assert {x["instance"] for x in read_catalog(tenant="KEEPUI")["items"]}=={"graf01"}
            page.locator("#keep-refresh").click()
            expect(page.locator("#keep-items")).to_contain_text("graf01")
            expect(page.locator("#keep-items")).not_to_contain_text("zbx01")
            page.locator("#keep-confirm").check()
            page.locator("#keep-remove-instance").select_option("graf01")
            page.locator("#keep-provider").select_option("zabbix")
            page.locator("#keep-instance").fill("zbx01")
            page.locator("#keep-edit").click()
            expect(page.locator("#keep-confirm")).not_to_be_checked()
            expect(page.locator("#keep-plan")).to_contain_text("zbx01")
            assert {x["instance"] for x in read_catalog(tenant="KEEPUI")["items"]}=={"graf01"}
            page.locator("#keep-confirm").check()
            page.locator("#keep-save").click()
            expect(page.locator("#keep-status")).to_contain_text("Enregistré")
            assert {x["instance"] for x in read_catalog(tenant="KEEPUI")["items"]}=={"zbx01"}
            page.locator("#keep-refresh").click()
            expect(page.locator("#keep-items")).to_contain_text("zbx01")
            page.locator("#keep-confirm").check()
            page.locator("#keep-remove-instance").select_option("zbx01")
            page.locator("#keep-remove").click()
            expect(page.locator("#keep-confirm")).not_to_be_checked()
            expect(page.locator("#keep-save")).to_be_disabled()
            assert len(read_catalog(tenant="KEEPUI")["items"])==1
            page.locator("#keep-confirm").check()
            page.locator("#keep-save").click()
            expect(page.locator("#keep-status")).to_contain_text("Enregistré")
            assert read_catalog(tenant="KEEPUI")["items"]==[]
            page.locator("#keep-refresh").click()
            expect(page.locator("#keep-status")).to_contain_text("0 connecteur(s)")
            expect(page.locator("#keep-remove")).to_be_disabled()
            # Revoke configuration permission while the authenticated browser is open.
            with db() as c:
                c.execute("UPDATE aiops.keep_connector_lab_grants SET revoked=true WHERE tenant_id=%s AND permission=%s",("KEEPUI","keep:configure"))
            page.locator("#keep-provider").select_option("grafana")
            page.locator("#keep-instance").fill("graf01")
            page.locator("#keep-add").click()
            page.locator("#keep-confirm").check()
            page.locator("#keep-save").click()
            expect(page.locator("#keep-save")).to_be_disabled()
            assert read_catalog(tenant="KEEPUI")["items"]==[]
            assert client.get("/api/portal/lab/keep").status_code==200
            with db() as c:
                c.execute("UPDATE aiops.keep_connector_lab_grants SET revoked=false,expires_at=%s WHERE tenant_id=%s AND permission=%s",(int(time.time())+300,"KEEPUI","keep:configure"))
            page.locator("#keep-refresh").click()
            expect(page.locator("#keep-status")).to_contain_text("0 connecteur(s)")
            expect(page.locator("#keep-confirm")).not_to_be_checked()
            page.locator("#keep-provider").select_option("grafana")
            page.locator("#keep-instance").fill("graf01")
            page.locator("#keep-add").click()
            page.locator("#keep-confirm").check()
            page.locator("#keep-save").click()
            expect(page.locator("#keep-status")).to_contain_text("Enregistré")
            assert {x["instance"] for x in read_catalog(tenant="KEEPUI")["items"]}=={"graf01"}
            page.locator("#keep-life-read").click()
            expect(page.locator("#keep-life-output")).to_contain_text("Identifiants invalides")
            page.locator("#keep-life-instance").fill("graf01")
            page.locator("#keep-life-ci").fill("node01")
            page.locator("#keep-life-id").fill("a"*64)
            page.locator("#keep-life-read").click()
            expect(page.locator("#keep-life-output")).to_contain_text("UNKNOWN")
            with db() as c:
                c.execute("UPDATE aiops.keep_connector_lab_grants SET revoked=true WHERE tenant_id=%s AND permission=%s",("KEEPUI","keep:read"))
            page.locator("#keep-life-read").click()
            expect(page.locator("#keep-life-output")).to_contain_text("accès refusé")
            with db() as c:
                c.execute("UPDATE aiops.keep_connector_lab_grants SET revoked=false,expires_at=%s WHERE tenant_id=%s AND permission=%s",(int(time.time())+300,"KEEPUI","keep:read"))
            page.locator("#keep-life-read").click()
            expect(page.locator("#keep-life-output")).to_contain_text("UNKNOWN")
            page.locator("#keep-life-discover").click()
            expect(page.locator("#keep-life-scope-status")).to_contain_text("1 périmètre")
            page.locator("#keep-life-scope").select_option(index=1)
            expect(page.locator("#keep-life-instance")).to_have_value("graf01")
            expect(page.locator("#keep-life-ci")).to_have_value("node01")
            page.locator("#keep-life-list").click()
            expect(page.locator("#keep-life-list-status")).to_contain_text("1 cycle")
            page.locator("#keep-life-read").click()
            expect(page.locator("#keep-life-output")).to_contain_text("SOURCE_FIRING")
            # Hold the detail response while the operator changes the selected CI.
            page.evaluate(r"""() => {
                const original=window.fetch;
                window.fetch=async (...args)=>{
                    const response=await original(...args);
                    if(/^\/api\/portal\/lab\/keep\/lifecycle\/[^/]+\/[^/]+\/[a-f0-9]{64}$/.test(String(args[0]))){
                        await new Promise(resolve=>{window.releaseKeepDetail=resolve;});
                    }
                    return response;
                };
            }""")
            page.locator("#keep-life-read").click()
            page.wait_for_function("typeof window.releaseKeepDetail === 'function'")
            page.locator("#keep-life-ci").fill("node02")
            page.evaluate("window.releaseKeepDetail()")
            expect(page.locator("#keep-life-read")).to_be_enabled()
            expect(page.locator("#keep-life-output")).to_have_text("")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors,errors
            page.screenshot(path=str(out/"keep-named-hd.png"),full_page=True)
            (out/"keep-named-browser.json").write_text(json.dumps({"viewport":[1920,1080],"synthetic_session":True,"mock_catalogue":False,"loopback_gateway_simulated":False,"production_authorized":False,"duplicate_save_prevented":True,"network_read_recovery":True,"stale_revision_rejected":True,"confirmed_removal":True,"confirmed_replacement":True,"configuration_diagnostic":True,"revoked_write_preserves_read":True,"grant_restoration_recovery":True,"stale_detail_discarded":True,"lifecycle_discovery":True,"lifecycle_read_revocation_recovery":True,"errors":errors}))
            browser.close()
    
finally:
    journal.cleanup()
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()

    replace_catalog([],tenant="KEEPUI")
    with db() as c:
        c.execute("DELETE FROM aiops.keep_connector_lab_grants WHERE tenant_id=%s",("KEEPUI",))
