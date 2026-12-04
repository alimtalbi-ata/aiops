"""Isolated native n8n owner bootstrap and canvas capture, no admission or execution."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright


def require(ok,msg):
    if not ok:
        raise RuntimeError(msg)


def main():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and
            os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and
            os.environ.get("GITHUB_REF_NAME")=="v3-spike/po-shared-runtime-20261204" and os.getuid()!=0,"CI only")
    phase=sys.argv[1]
    require(phase in ("setup","canvas"),"phase")
    origin=os.environ["V3_N8N_PREFLIGHT_ORIGIN"]
    u=urlsplit(origin)
    require(u.scheme=="http" and u.hostname=="127.0.0.1" and u.port and
            1024<=u.port<=65535 and u.port not in (7770,7777,7790)
            and origin==f"http://127.0.0.1:{u.port}","loopback")
    private=Path(os.environ["RUNNER_TEMP"])/"n8n-bootstrap-private"
    out=Path(os.environ["RUNNER_TEMP"])/"n8n-bootstrap-proof"
    require(private.resolve()==private and private.stat().st_uid==os.getuid()
            and not private.stat().st_mode & 0o077,"private workspace")
    sha=os.environ["GITHUB_SHA"]
    require(re.fullmatch(r"[a-f0-9]{40}",sha),"SHA")
    def record(name,row):
        row.update(source_sha=sha,production_authorized=False,execution_submitted=False)
        (out/name).write_text(json.dumps(row,sort_keys=True,indent=2)+"\n")
    def progress(stage):
        record("browser-phase-"+phase+".json",{"classification":"N8N_BOOTSTRAP_PHASE_ONLY","phase":phase,"stage":stage})
        print("n8n browser "+phase+": "+stage,flush=True)
    progress("before_browser_launch")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,timeout=20000)
        progress("browser_launched")
        try:
            ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                                    locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
            ctx.set_default_timeout(15000)
            if phase=="setup":
                progress("before_settings")
                # Configure the owner BEFORE importing any CLI workflow into the new volume.
                settings=ctx.request.get(origin+"/rest/settings",timeout=10000,max_redirects=0)
                record("owner-checkpoint.json",{"classification":"N8N_BOOTSTRAP_STATUS_ONLY","settings_http":settings.status})
                require(settings.ok,"settings unavailable")
                progress("before_owner_setup")
                response=ctx.request.post(origin+"/rest/owner/setup",data={
                    "email":"owner@example.com","firstName":"AIOPS","lastName":"LAB",
                    "password":"V3Lab!"+secrets.token_hex(24)},timeout=30000,max_redirects=0)
                # Retain status, never raw response body, headers, password or cookie.
                record("owner-checkpoint.json",{"classification":"N8N_BOOTSTRAP_STATUS_ONLY",
                    "settings_http":settings.status,"owner_setup_http":response.status,"owner_setup_ok":response.ok})
                require(response.ok,"owner setup HTTP "+str(response.status))
                progress("owner_setup_verified")
                ctx.storage_state(path=str(private/"browser-state.json"))
                progress("private_state_saved")
                return
            state=private/"browser-state.json"
            require(state.stat().st_uid==os.getuid() and not state.stat().st_mode & 0o077,"private browser state")
            progress("before_restore_session")
            ctx.close()
            ctx=browser.new_context(storage_state=str(state),viewport={"width":1920,"height":1080},
                                    device_scale_factor=1,locale="en-US",timezone_id="UTC",
                                    service_workers="block",accept_downloads=False)
            blocked=[]
            def fence(route):
                q=route.request; x=urlsplit(q.url)
                if (x.scheme,x.netloc)==("http",u.netloc) and q.method in ("GET","HEAD"):
                    route.continue_()
                else:
                    blocked.append(q.method)
                    route.abort()
            ctx.set_default_timeout(15000)
            ctx.route("**/*",fence)
            # Native editor needs its local push channel; no browser-originated
            # WebSocket messages may reach the server in this read-only preflight.
            def push_fence(ws):
                x=urlsplit(ws.url)
                if (x.scheme,x.netloc,x.path)!=("ws",u.netloc,"/rest/push"):
                    blocked.append("WS")
                    ws.close()
                    return
                ws.on_message(lambda message: blocked.append("WS_MESSAGE"))
                ws.connect_to_server()
            ctx.route_web_socket("**/*",push_fence)
            # Read-only native API: distinguish authentication/ownership from canvas rendering.
            workflow_id="V3N8NBOOTSTRAP01"
            probe=ctx.request.get(origin+"/rest/workflows/"+workflow_id,timeout=10000,max_redirects=0)
            identity_ok=False
            nodes_ok=False
            if probe.ok:
                try:
                    data=probe.json().get("data",{})
                    identity_ok=data.get("id")==workflow_id
                    names={n.get("name") for n in data.get("nodes",[]) if isinstance(n,dict)}
                    nodes_ok={"Manual LAB trigger","Create canonical DEMO incident and Run"} <= names
                except (ValueError,TypeError,AttributeError):
                    pass
            record("canvas-access.json",{"classification":"N8N_NATIVE_READ_ACCESS_ONLY",
                "workflow_http":probe.status,"workflow_identity_ok":identity_ok,
                "expected_nodes_present":nodes_ok})
            require(probe.ok and identity_ok and nodes_ok,
                    "native workflow read access failed: HTTP "+str(probe.status))
            progress("before_navigation")
            page=ctx.new_page()
            resp=page.goto(origin+"/workflow/V3N8NBOOTSTRAP01",wait_until="domcontentloaded",timeout=20000)
            progress("navigation_returned")
            require(resp is not None and resp.ok and urlsplit(page.url).netloc==u.netloc,"native navigation")
            try:
                page.get_by_text("Manual LAB trigger",exact=True).first.wait_for(timeout=20000)
            finally:
                record("canvas-navigation.json",{"classification":"N8N_CANVAS_NAVIGATION_ONLY",
                    "workflow_route":urlsplit(page.url).path=="/workflow/"+workflow_id,
                    "signin_route":urlsplit(page.url).path.startswith("/signin"),
                    "blocked_requests":len(blocked)})
            progress("trigger_visible")
            page.get_by_text("Create canonical DEMO incident and Run",exact=True).first.wait_for(timeout=20000)
            progress("workflow_visible")
            require("/workflow/V3N8NBOOTSTRAP01" in page.url,"workflow identity")
            progress("before_capture")
            png=page.screenshot(animations="disabled",timeout=20000)
            require(png.startswith(b"\x89PNG\r\n\x1a\n"),"PNG")
            (out/"n8n-workflow.png").write_bytes(png)
            record("receipt.json",{"classification":"V3_NATIVE_N8N_CANVAS_ONLY","result":"PASS",
                 "workflow_id":"V3N8NBOOTSTRAP01","capture_sha256":hashlib.sha256(png).hexdigest(),
                 "viewport":[1920,1080],"owner_before_import":True,"blocked_requests":len(blocked),
                 "business_runtime_present":False,"execution_result_qualified":False})
            progress("capture_written")
        finally:
            print("n8n browser "+phase+": closing",flush=True)
            browser.close()
            print("n8n browser "+phase+": closed",flush=True)

if __name__=="__main__":
    main()
