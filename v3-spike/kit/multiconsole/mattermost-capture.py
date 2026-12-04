"""Actual native Mattermost slash command capture, isolated synthetic CI only."""
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def main():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and
            os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.getuid()!=0 and
            os.environ.get("MM_LAB_BACKEND_MODE")=="real","disposable nonroot LAB only")
    root=Path(os.environ["RUNNER_TEMP"])/"mm-proof"
    proof=json.loads(Path(os.environ["MM_LAB_PROOF_FILE"]).read_text())
    require(proof["classification"]=="V3_NATIVE_MATTERMOST_CANONICAL_CHATOPS" and
            proof["source_sha"]==os.environ["GITHUB_SHA"] and proof["result"]=="PASS","API proof")
    binding_root=Path(os.environ["MM_LAB_BINDING_DIR"])
    expected=json.loads((binding_root/"expected.json").read_text())
    binding=json.loads((binding_root/"binding.json").read_text())
    loginfile=Path(os.environ["MM_LAB_BROWSER_LOGIN_FILE"])
    require(not loginfile.is_symlink() and loginfile.stat().st_uid==os.getuid() and
            not loginfile.stat().st_mode & 0o077,"private login file")
    login=json.loads(loginfile.read_text())
    loginfile.unlink()
    port=int(os.environ["MM_LAB_PORT"])
    require(1024<=port<=65535 and port not in (7770,7777,7790),"loopback port")
    origin=f"http://127.0.0.1:{port}"
    host=urlsplit(origin).netloc
    calls=0
    denied=0
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                                    locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
            response=ctx.request.post(origin+"/api/v4/users/login",data=login,timeout=30000,max_redirects=0)
            del login
            require(response.ok,"native login HTTP "+str(response.status))
            # Native login session only. No cookie/token emitted into an artifact.
            phase="view"
            def fence(route):
                nonlocal calls,denied
                q=route.request
                u=urlsplit(q.url)
                local=(u.scheme,u.netloc)==("http",host)
                if local and q.method in ("GET","HEAD"):
                    route.continue_()
                    return
                if local and q.method=="POST" and u.path=="/api/v4/commands/execute" and phase=="execute" and calls==0:
                    try:
                        data=q.post_data_json
                        ok=(data["command"]=="/aiops incident" and data["channel_id"]==binding["channel_id"]
                            and data["team_id"]==binding["team_id"])
                    except (KeyError,TypeError,ValueError):
                        ok=False
                    if ok:
                        calls+=1
                        route.continue_()
                        return
                denied+=1
                route.abort()
            ctx.route("**/*",fence)
            # Mattermost delivers ephemeral responses over its own websocket.
            # No off-origin socket; the ordinary native connection is needed for events.
            def socket_fence(ws):
                u=urlsplit(ws.url)
                if (u.scheme,u.netloc)==("ws",host) and u.path=="/api/v4/websocket":
                    ws.connect_to_server()
                else:
                    ws.close()
            ctx.route_web_socket("**/*",socket_fence)
            page=ctx.new_page()
            page.goto(origin+"/aiops-lab/channels/incident-lab",wait_until="domcontentloaded")
            page.wait_for_function("() => document.body.innerText.includes('Incident lab')",timeout=45000)
            box=page.locator("#post_textbox")
            box.wait_for(state="visible",timeout=30000)
            phase="execute"
            box.fill("/aiops incident")
            with page.expect_response(lambda r:r.request.method=="POST" and
                 urlsplit(r.url).netloc==host and urlsplit(r.url).path=="/api/v4/commands/execute",timeout=30000) as pending:
                box.press("Enter")
            require(pending.value.ok and calls==1,"native command response")
            phase="view"
            required=[expected["run_id"],expected["incident_id"],"UNKNOWN","DENY"]
            required.extend(e["evidence_id"] for e in expected["sources"])
            page.wait_for_function("(items) => items.every(x => document.body.innerText.includes(x))",arg=required,timeout=45000)
            require("MOCK BACKEND" not in page.locator("body").inner_text(),"mock response rejected")
            png=page.screenshot(animations="disabled")
            require(png.startswith(b"\x89PNG\r\n\x1a\n"),"PNG")
        finally:
            browser.close()
    out=root/"capture"
    out.mkdir(exist_ok=False)
    (out/"mattermost-chatops.png").write_bytes(png)
    (out/"receipt.json").write_text(json.dumps({
        "classification":"V3_NATIVE_MATTERMOST_CHATOPS_CAPTURE","result":"PASS",
        "source_sha":proof["source_sha"],"run_id":expected["run_id"],"incident_id":expected["incident_id"],
        "evidence_count":len(expected["sources"]),"viewport":[1920,1080],
        "capture_sha256":hashlib.sha256(png).hexdigest(),"native_commands_forwarded":calls,
        "blocked_http_requests":denied,"production_authorized":False},sort_keys=True)+"\n")

if __name__=="__main__":
    main()
