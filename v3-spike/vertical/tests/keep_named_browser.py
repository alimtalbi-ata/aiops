"""Browser UI qualification with synthetic identity and catalogue, not OIDC qualification."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright, expect
from portal.keep_named_operator_app import compose_operator_app

out=Path(sys.argv[1])
out.mkdir(parents=True,exist_ok=True)
origin="https://keep.lab.invalid"
with patch("portal.oidc_session._config",return_value=SimpleNamespace(origin=origin)), patch("portal.oidc_session._session_from_cookie",return_value=object()):
    client=TestClient(compose_operator_app(tenant="KEEPUI",token="x"*48),base_url=origin)
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(viewport={"width":1920,"height":1080})
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        def route(r):
            path=r.request.url.removeprefix(origin)
            if path=="/api/portal/lab/keep":
                r.fulfill(json={"items":[{"instance":"graf01","provider":"grafana","state":"CONFIGURED_DISABLED","enabled":False,"production_authorized":False}],"production_authorized":False})
                return
            if path not in ("/","/keep-ui.js","/keep-ui.css"):
                r.abort()
                return
            response=client.get(path)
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
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors,errors
        page.screenshot(path=str(out/"keep-named-hd.png"),full_page=True)
        (out/"keep-named-browser.json").write_text(json.dumps({"viewport":[1920,1080],"synthetic_session":True,"mock_catalogue":True,"production_authorized":False,"errors":errors}))
        browser.close()
