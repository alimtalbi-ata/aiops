"""Actual native Mattermost slash command capture, isolated synthetic CI only."""
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urljoin,urlsplit


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def browser_login_target(current,href,origin):
    """Recognize the official desktop interstitial and its browser login link."""
    page=urlsplit(current)
    root=urlsplit(origin)
    require((page.scheme,page.netloc,page.path)==(root.scheme,root.netloc,"/landing")
            and page.fragment=="/login" and not page.query,"unexpected native landing route")
    require(isinstance(href,str) and not any(ord(ch)<32 for ch in href),"missing browser link")
    target=urlsplit(urljoin(origin,href))
    require((target.scheme,target.netloc,target.path)==(root.scheme,root.netloc,"/login")
            and not target.query and not target.fragment,"foreign native browser login link")
    return target.geturl()


ROLE_QUERY="/api/v4/roles/names"
LAB_ROLES=frozenset({"system_user","system_guest","system_admin",
                     "team_user","team_guest","team_admin",
                     "channel_user","channel_guest","channel_admin"})


def readonly_role_lookup(url,method,origin,authenticated,body):
    """Mattermost v12.1.0 uses POST for this read-only authenticated lookup."""
    u=urlsplit(url)
    expected=urlsplit(origin)
    return (authenticated is True and method=="POST"
            and (u.scheme,u.netloc,u.path)==(expected.scheme,expected.netloc,ROLE_QUERY)
            and not u.query and not u.fragment and type(body) is list and 1<=len(body)<=12
            and all(type(role) is str and role in LAB_ROLES for role in body))


def prepare_native_submission(page,box,command="/aiops incident"):
    """Update the genuine editor by key events; send only via its native button."""
    box.click()
    box.press("Control+a")
    box.press("Backspace")
    box.press_sequentially(command,delay=35)
    page.wait_for_function("""(command) => {
        const input = document.getElementById("post_textbox");
        const button = document.querySelector('#post-create [data-testid="SendMessageButton"]');
        return input && (input.value ?? input.innerText ?? "").trim() === command &&
            button && button.getClientRects().length > 0 && !button.disabled &&
            button.getAttribute("aria-disabled") !== "true";
    }""",arg=command,timeout=10000)
    button=page.locator('#post-create [data-testid="SendMessageButton"]')
    require(button.count()==1 and button.is_enabled(),"single native Send Now required")
    return button


def main():
    from playwright.sync_api import sync_playwright
    require(os.environ.get("GITHUB_ACTIONS")=="true" and
            os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.getuid()!=0 and
            os.environ.get("MM_LAB_BACKEND_MODE")=="real","disposable nonroot LAB only")
    root=Path(os.environ["RUNNER_TEMP"])/"mm-proof"
    proof=json.loads(Path(os.environ["MM_LAB_PROOF_FILE"]).read_text())
    historical=os.getenv("V3_MM_E32_BROWSER")=="1"
    native=os.getenv("GITHUB_REF_NAME")=="archive/v3-e32-central-negative-mattermost-20261208"
    require(not historical or ((native or os.getenv("GITHUB_REF_NAME")=="qa/v3-convergence-e32-receipt-20261207") and os.getenv("V3_MM_MEASURED_HISTORY")=="1"),"E32 isolated historical profile")
    require(proof["classification"]==("V3_NATIVE_MATTERMOST_MEASURED_HISTORY_READBACK" if historical else "V3_NATIVE_MATTERMOST_CANONICAL_CHATOPS") and
            proof["source_sha"]==os.environ["GITHUB_SHA"] and proof["result"]=="PASS","API proof")
    binding_root=Path(os.environ["MM_LAB_BINDING_DIR"])
    expected=json.loads((binding_root/"expected.json").read_text())
    command="/aiops incident"
    if historical:
        require(expected["classification"]==("V3_E32_NATIVE_NEGATIVE_SIGNED_HISTORICAL_CONSOLE_DOSSIERS" if native else "V3_E32_CACHE_HISTORICAL_CONSOLE_DOSSIERS") and expected["historical_only"] is True
                and expected["live_runtime_bound"] is False and expected["production_authorized"] is False
                and expected["source_sha"]==("107287a5e85be0cc2aaf7cee838cf4a03210333e" if native else "559d6863cefb941b1b184ed08600509214844cbf")
                and expected["archive_sha256"]==("sha256:470436d25d0ae351f9f8c5c845b956b2f0854e56d84f03f28a3e8fb6c01fc536" if native else "83ff7e474130dbfbe990240577be3a7a901c2933f2d2b428593e049bc21d027a")
                and len(expected["cases"])==len(proof["cases"])==1,"exact archive")
        case=expected["cases"][0]
        require(case["run_id"]==("RUN-DA1D95B8378918DE" if native else "RUN-2EE074F2FDE95DAB") and case["text_sha256"]==proof["cases"][0]["text_sha256"]
                and len(case["evidence"])==3 and hashlib.sha256(case["mattermost"]["text"].encode()).hexdigest()==case["text_sha256"],"exact dossier")
        if native:
            require(expected["recorded_core_status"]=="BLOCKED" and expected["recorded_core_version"]==4 and expected["temporal_run_id"]=="01a25629-0442-72f8-b3b2-67780835bf6e","native terminal identity")
        command="/aiops history "+case["run_id"]
        expected=dict(case,sources=case["evidence"])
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
    checkpoint={"classification":"V3_NATIVE_MATTERMOST_BROWSER_DIAGNOSTIC",
                "source_sha":proof["source_sha"],"production_authorized":False,"command_forwarded":0}
    def save():
        (root/"browser-diagnostic.json").write_text(json.dumps(checkpoint,sort_keys=True,indent=2)+"\n")
    save()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                                    locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
            # Native login must establish the web client's own session state.
            # The prior API-only login returned 200 but users/me returned 401.
            phase="login"
            login_calls=0
            role_reads=0
            session_verified=False
            session_headers={}
            blocked_local=[]
            command_requests=0
            def fence(route):
                nonlocal calls,denied,login_calls,role_reads,command_requests
                q=route.request
                u=urlsplit(q.url)
                local=(u.scheme,u.netloc)==("http",host)
                if local and q.method in ("GET","HEAD"):
                    if session_headers and u.path.startswith("/api/v4/"):
                        route.continue_(headers={**q.headers,"authorization":session_headers["Authorization"]})
                    else:
                        route.continue_()
                    return
                if local and q.method=="POST" and u.path=="/api/v4/users/login" and phase=="login" and login_calls==0:
                    try:
                        data=q.post_data_json
                        ok=(data["login_id"]==login["login_id"] and data["password"]==login["password"])
                    except (KeyError,TypeError,ValueError):
                        ok=False
                    if ok:
                        login_calls+=1
                        route.continue_()
                        return
                if local and q.method=="POST" and u.path==ROLE_QUERY and phase=="view" and role_reads<8:
                    try:
                        role_body=q.post_data_json if len(q.post_data or "")<=1024 else None
                    except (TypeError,ValueError):
                        role_body=None
                    if readonly_role_lookup(q.url,q.method,origin,session_verified,role_body):
                        role_reads+=1
                        checkpoint["readonly_role_reads"]=role_reads
                        save()
                        if session_headers:
                            route.continue_(headers={**q.headers,"authorization":session_headers["Authorization"]})
                        else:
                            route.continue_()
                        return
                if local and q.method=="POST" and u.path=="/api/v4/commands/execute":
                    command_requests+=1
                    checkpoint["native_command_requests_seen"]=command_requests
                    save()
                if local and q.method=="POST" and u.path=="/api/v4/commands/execute" and phase=="execute" and calls==0:
                    try:
                        data=q.post_data_json
                        ok=(data["command"]==command and data["channel_id"]==binding["channel_id"]
                            and data["team_id"]==binding["team_id"])
                    except (KeyError,TypeError,ValueError):
                        ok=False
                    if ok:
                        calls+=1
                        checkpoint["command_forwarded"]=calls
                        save()
                        if session_headers:
                            route.continue_(headers={**q.headers,"authorization":session_headers["Authorization"]})
                        else:
                            route.continue_()
                        return
                denied+=1
                if local and len(blocked_local)<40:
                    # No URLs, query strings, bodies, headers or opaque path segments.
                    family=u.path.split("/")[:4]
                    blocked_local.append({"method":q.method,"api_family":family[3] if len(family)>3 and family[1:3]==["api","v4"] and family[3] in ("users","channels","teams","preferences","posts","commands","status","plugins") else "other"})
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
            # Diagnose actual initial navigation, not another speculative selector.
            errors=[]
            page.on("pageerror",lambda e: errors.append(type(e).__name__))
            nav=page.goto(origin+"/login",wait_until="domcontentloaded",timeout=30000)
            # Known routes only; never persist opaque URLs or arbitrary page text.
            def navigation_state():
                u=urlsplit(page.url)
                path=u.path.rstrip("/") or "/"
                known=("/", "/login", "/landing", "/signup_user_complete", "/select_team", "/error",
                       "/aiops-lab/channels/incident-lab")
                checkpoint.update(navigation_http=nav.status if nav else None,
                    navigation_same_origin=(u.scheme,u.netloc)==("http",host),
                    navigation_route=path if path in known else "OTHER",
                    page_errors=len(errors),
                    script_count=page.locator("script[src]").count(),
                    app_root_present=page.locator("#root").count()>0)
                save()
            navigation_state()
            require(nav is not None and nav.ok and urlsplit(page.url).netloc==host,
                    "native login navigation failed")
            login_field=page.locator('input#input_loginId, input[name="loginId"], input[name="login_id"], input[type="email"], input[autocomplete="username"]').first
            password_field=page.locator('input[type="password"]').first
            # Mattermost native login can use a plain text username input.
            # Select the unique visible, editable text field inside the password form.
            form=page.locator("form").filter(has=page.locator('input[type="password"]:visible'))
            try:
                page.wait_for_function("""() => location.pathname === "/landing" ||
                    Array.from(document.querySelectorAll('input[type="password"]'))
                         .some(e => e.getClientRects().length > 0)""",timeout=30000)
                if urlsplit(page.url).path=="/landing":
                    button=page.get_by_role("link",name="View in Browser",exact=True)
                    button.wait_for(state="visible",timeout=15000)
                    target=browser_login_target(page.url,button.get_attribute("href"),origin)
                    # Follow the supported native action, preserving app state and HTTP fences.
                    button.click(timeout=10000)
                    page.wait_for_url(target,timeout=15000)
                    checkpoint["native_landing_browser_link"]=True
                    save()
                password_field.wait_for(state="visible",timeout=15000)
                if login_field.count()==0 or not login_field.is_visible():
                    candidates=form.locator('input:visible:not([disabled]):not([readonly]):not([type]), input[type="text"]:visible:not([disabled]):not([readonly])')
                    require(candidates.count()==1,"ambiguous native login input")
                    login_field=candidates.first
                login_field.wait_for(state="visible",timeout=10000)
            finally:
                navigation_state()
                checkpoint.update(login_route=urlsplit(page.url).path=="/login",
                    visible_password_inputs=page.locator('input[type="password"]:visible').count(),
                    visible_text_inputs=page.locator('input[type="text"]:visible').count(),
                    blocked_http_requests=denied,blocked_local=blocked_local)
                save()
            login_field.fill(login["login_id"])
            password_field.fill(login["password"])
            # Press Enter on the actual native form, not a direct API login.
            with page.expect_response(lambda r:r.request.method=="POST" and
                    urlsplit(r.url).netloc==host and urlsplit(r.url).path=="/api/v4/users/login",timeout=30000) as pending_login:
                password_field.press("Enter")
            response=pending_login.value
            checkpoint.update(login_http=response.status,login_requests_forwarded=login_calls)
            save()
            require(response.ok and login_calls==1,"native form login HTTP "+str(response.status))
            phase="view"
            # Retain no token values, only cookie presence and HTTP statuses.
            checkpoint["session_cookie_present"]=any(x["name"]=="MMTOKEN" for x in ctx.cookies(origin))
            me=ctx.request.get(origin+"/api/v4/users/me",timeout=10000,max_redirects=0)
            checkpoint["session_http"]=me.status
            save()
            # Some HTTP-only LAB deployments expose the native login token as a
            # response header instead of a usable cookie. Scope that *actual*
            # server-issued credential to same-origin API requests only.
            session_headers={}
            if not me.ok:
                token=response.headers.get("token")
                require(isinstance(token,str) and 20<=len(token)<=256 and token.isascii()
                        and all(33<=ord(ch)<=126 for ch in token),"native session token missing")
                session_headers={"Authorization":"Bearer "+token}
                me=ctx.request.get(origin+"/api/v4/users/me",headers=session_headers,timeout=10000,max_redirects=0)
                checkpoint["header_session_http"]=me.status
                checkpoint["session_transport"]="NATIVE_LOGIN_HEADER"
            else:
                checkpoint["session_transport"]="NATIVE_COOKIE"
            save()
            require(me.ok and me.json()["username"]=="laboperator","authenticated native identity")
            team=ctx.request.get(origin+"/api/v4/teams/"+binding["team_id"],headers=session_headers,timeout=10000,max_redirects=0)
            channel=ctx.request.get(origin+"/api/v4/channels/"+binding["channel_id"],headers=session_headers,timeout=10000,max_redirects=0)
            checkpoint.update(team_http=team.status,channel_http=channel.status)
            save()
            require(team.ok and channel.ok,"bound team/channel unavailable")
            require(team.json()["name"]=="aiops-lab" and channel.json()["name"]=="incident-lab"
                    and channel.json()["team_id"]==binding["team_id"],"bound channel identity")
            session_verified=True
            checkpoint["identity_verified"]=True
            save()
            del login
            response=page.goto(origin+"/aiops-lab/channels/incident-lab",wait_until="domcontentloaded",timeout=30000)
            checkpoint["navigation_http"]=response.status if response else None
            save()
            box=page.locator("#post_textbox")
            try:
                box.wait_for(state="visible",timeout=45000)
                require(urlsplit(page.url).netloc==host and urlsplit(page.url).path.rstrip("/")==
                        "/aiops-lab/channels/incident-lab","wrong channel route")
                # The actual channel identity was checked above; avoid a case-sensitive
                # text wait on a localized or differently capitalized display name.
                require(page.get_by_text("Incident lab",exact=True).count()>0 or
                        "incident lab" in page.locator("body").inner_text().casefold(),"channel not rendered")
                checkpoint["channel_rendered"]=True
                channel_png=page.screenshot(animations="disabled")
                require(channel_png.startswith(b"\x89PNG\r\n\x1a\n"),"channel PNG")
                partial=root/"channel-checkpoint"
                partial.mkdir(exist_ok=False)
                (partial/"mattermost-channel.png").write_bytes(channel_png)
                (partial/"receipt.json").write_text(json.dumps({
                    "classification":"V3_NATIVE_MATTERMOST_CHANNEL_ONLY","source_sha":proof["source_sha"],
                    "result":"PASS","capture_sha256":hashlib.sha256(channel_png).hexdigest(),
                    "viewport":[1920,1080],"command_result_qualified":False,"production_authorized":False},sort_keys=True)+"\n")
            finally:
                checkpoint.update(blocked_http_requests=denied,blocked_local=blocked_local,
                                  app_content_present=page.locator("#app-content").count()>0,
                                  composer_present=box.count()>0,readonly_role_reads=role_reads,
                                  expected_channel_path=urlsplit(page.url).path.rstrip("/")=="/aiops-lab/channels/incident-lab")
                save()
            send_button=prepare_native_submission(page,box,command)
            checkpoint["native_send_button_ready"]=True
            save()
            phase="execute"
            with page.expect_response(lambda r:r.request.method=="POST" and
                 urlsplit(r.url).netloc==host and urlsplit(r.url).path=="/api/v4/commands/execute",timeout=30000) as pending:
                send_button.click(timeout=10000)
            checkpoint["command_http"]=pending.value.status
            save()
            require(pending.value.ok and calls==1,"native command response")
            if historical:
                actual=pending.value.json()
                require(actual["response_type"]=="ephemeral" and actual["text"]==expected["mattermost"]["text"],"native browser response equality")
            phase="view"
            required=[expected["run_id"],expected["incident_id"],"UNKNOWN","DENY"]
            if historical:
                required.extend(["HISTORICAL LAB",("NOT_RECOVERED" if native else "RECOVERED"),"BASELINE: 5/5","INCIDENT: 0/5",("AFTER: 0/5" if native else "AFTER: 5/5")])
                if native:
                    required.extend(["Core terminal state: BLOCKED","Core version: 4","01a25629-0442-72f8-b3b2-67780835bf6e","Learn: NOT ELIGIBLE"])
            required.extend(x for e in expected["sources"] for x in (e["evidence_id"],e["payload_hash"]))
            page.wait_for_function("(items) => items.every(x => document.body.innerText.includes(x))",arg=required,timeout=45000)
            require("MOCK BACKEND" not in page.locator("body").inner_text(),"mock response rejected")
            png=page.screenshot(animations="disabled")
            require(png.startswith(b"\x89PNG\r\n\x1a\n"),"PNG")
        finally:
            checkpoint.update(command_forwarded=calls,blocked_http_requests=denied)
            save()
            browser.close()
    out=root/"capture"
    out.mkdir(exist_ok=False)
    (out/"mattermost-chatops.png").write_bytes(png)
    (out/"receipt.json").write_text(json.dumps({
        "classification":"V3_NATIVE_MATTERMOST_E32_HISTORICAL_CAPTURE" if historical else "V3_NATIVE_MATTERMOST_CHATOPS_CAPTURE","result":"PASS",
        **({"historical_only":True,"live_runtime_bound":False,"text_sha256":expected["text_sha256"],"business_requests_forwarded":0} if historical else {}),
        "source_sha":proof["source_sha"],"run_id":expected["run_id"],"incident_id":expected["incident_id"],
        "evidence_count":len(expected["sources"]),"viewport":[1920,1080],
        "capture_sha256":hashlib.sha256(png).hexdigest(),"native_commands_forwarded":calls,
        "blocked_http_requests":denied,"readonly_role_reads":role_reads,"production_authorized":False},sort_keys=True)+"\n")

if __name__=="__main__":
    main()
