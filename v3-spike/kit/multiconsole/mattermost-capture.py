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
    historical=os.environ.get("V3_MM_MEASURED_HISTORY")=="1"
    require(proof["classification"]==("V3_NATIVE_MATTERMOST_MEASURED_HISTORY_READBACK" if historical else "V3_NATIVE_MATTERMOST_CANONICAL_CHATOPS") and
            proof["source_sha"]==os.environ["GITHUB_SHA"] and proof["result"]=="PASS","API proof")
    binding_root=Path(os.environ["MM_LAB_BINDING_DIR"])
    expected=json.loads((binding_root/"expected.json").read_text())
    binding=json.loads((binding_root/"binding.json").read_text())
    if historical:
        campaign=os.getenv("V3_MM_MEASURED_CAMPAIGN")=="1"
        keys=("report_sha256","restart_sha256","binding_sha256","service_ids") if campaign else ("archive_sha256",)
        require(expected["historical_only"] is True and expected["live_runtime_bound"] is False
                and expected["production_authorized"] is False and proof["production_authorized"] is False
                and all(expected[k]==proof[k] for k in keys)
                and expected["source_sha"]==proof["historical_source_sha"],"historical identity")
        if campaign:
            require(expected["classification"]=="V3_MEASURED_CAMPAIGN_CONSOLE_DOSSIERS"
                    and expected["source_sha"]==os.environ["GITHUB_SHA"]
                    and expected["same_campaign_runtime_verified_at_export"] is True,"campaign provenance")
        provenance={k:proof[k] for k in keys}
        require({(c["run_id"],c["text_sha256"]) for c in expected["cases"]}==
                {(c["run_id"],c["text_sha256"]) for c in proof["cases"]}
                and len(expected["cases"])==len(proof["cases"]),"complete historical inventory")
        case=expected["cases"][0]
        verified=[r for r in proof["cases"] if r["run_id"]==case["run_id"]]
        require(len(verified)==1 and verified[0]["text_sha256"]==case["text_sha256"]
                and hashlib.sha256(case["mattermost"]["text"].encode()).hexdigest()==case["text_sha256"],"historical response identity")
        expected={**case,"sources":case["evidence"]}
    command="/aiops history "+expected["run_id"] if historical else "/aiops incident"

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
            session_headers={}
            blocked_local=[]
            verified_role_names=set()
            def fence(route):
                nonlocal calls,denied,login_calls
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
                # Native client resolves permission roles with a read-only POST.
                # Restrict it to roles independently read and bound to this operator.
                if local and phase=="view" and checkpoint.get("identity_verified") is True and q.method=="POST" and u.path=="/api/v4/roles/names":
                    try:
                        names=q.post_data_json
                        ok=(type(names) is list and 1<=len(names)<=20 and
                            all(type(n) is str and n in verified_role_names for n in names))
                    except (TypeError,ValueError):
                        ok=False
                    if ok and checkpoint.get("role_reads_forwarded",0)<20:
                        checkpoint["role_reads_forwarded"]=checkpoint.get("role_reads_forwarded",0)+1
                        save()
                        # Native cookie authentication may have been verified without a bearer token.
                        if session_headers:
                            route.continue_(headers={**q.headers,"authorization":session_headers["Authorization"]})
                        else:
                            route.continue_()
                        return
                # Mattermost uses POST for this read-only batch status lookup.
                # Admit only bounded native user IDs after identity verification.
                if local and phase=="view" and checkpoint.get("identity_verified") is True and q.method=="POST" and u.path=="/api/v4/users/status/ids":
                    try:
                        ids=q.post_data_json
                        ok=(isinstance(ids,list) and 1<=len(ids)<=100 and
                            all(isinstance(x,str) and len(x)==26 and x.isascii() and x.isalnum() and x==x.lower() for x in ids))
                    except (TypeError,ValueError):
                        ok=False
                    if ok and checkpoint.get("status_reads_forwarded",0)<20:
                        checkpoint["status_reads_forwarded"]=checkpoint.get("status_reads_forwarded",0)+1
                        save()
                        if session_headers:
                            route.continue_(headers={**q.headers,"authorization":session_headers["Authorization"]})
                        else:
                            route.continue_()
                        return
                # Acknowledge only the already verified synthetic channel view.
                # This updates the operator's own read state, never posts or commands.
                if local and phase=="view" and checkpoint.get("identity_verified") is True and q.method=="POST" and u.path=="/api/v4/channels/members/me/view":
                    try:
                        data=q.post_data_json
                        ok=(isinstance(data,dict) and set(data)<= {"channel_id","prev_channel_id"}
                            and data.get("channel_id")==binding["channel_id"]
                            and data.get("prev_channel_id","") in ("",binding["channel_id"]))
                    except (TypeError,ValueError):
                        ok=False
                    if ok and checkpoint.get("channel_views_forwarded",0)<3:
                        checkpoint["channel_views_forwarded"]=checkpoint.get("channel_views_forwarded",0)+1
                        save()
                        route.continue_(headers={**q.headers,"authorization":session_headers["Authorization"]} if session_headers else q.headers)
                        return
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
                    parts=u.path.strip("/").split("/")
                    # Classify fixed endpoint words only; redact all IDs and unknown segments.
                    safe_words={"api","v4","users","me","channels","teams","preferences","posts",
                                "commands","status","plugins","roles","names","view","members","sessions","active",
                                "typing","unread","read","search","ids","profiles","timezone",
                                "client","config","telemetry","analytics","websocket","login",
                                "notify_props","last_activity","status","custom_status"}
                    endpoint="/".join(p if p in safe_words else "*" for p in parts[:8])
                    blocked_local.append({"method":q.method,"api_family":family[3] if len(family)>3 and family[1:3]==["api","v4"] and family[3] in ("users","channels","teams","preferences","posts","commands","status","plugins") else "other",
                                          "endpoint_shape":endpoint})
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
                known=("/", "/landing", "/login", "/signup_user_complete", "/select_team", "/error",
                       "/aiops-lab/channels/incident-lab")
                # Record only fixed route categories; never persist opaque paths or queries.
                route_family=next((x for x in ("landing","login","signup","signup_user_complete","select_team","create_team","onboarding","setup","error","admin_console","oauth","mfa","reset_password","channels") if path=="/"+x or path.startswith("/"+x+"/")), "OTHER")
                checkpoint["navigation_route_family"]=route_family
                checkpoint["navigation_path_segments"]=len([x for x in path.split("/") if x])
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
            login_field=page.locator('input[data-testid="login-id-input"][name="loginId"]:visible')
            password_field=page.locator('input[type="password"]:visible')
            # Mattermost native login can use a plain text username input.
            # Select the unique visible, editable text field inside the password form.
            form=page.locator("form").filter(has=page.locator('input[type="password"]:visible'))
            try:
                # Mattermost can route fresh browser profiles to its native app chooser.
                # Wait for either the password form or the known landing route.
                # Native locators work under the application's strict CSP.
                # No eval polling and no bypass_csp.
                chooser=page.get_by_role("button",name="View in Browser",exact=False).or_(
                    page.get_by_role("link",name="View in Browser",exact=False))
                password_field.or_(chooser).first.wait_for(state="visible",timeout=30000)
                if urlsplit(page.url).path=="/landing":
                    require(urlsplit(page.url).netloc==host,"local landing route")
                    chooser=page.get_by_role("button",name="View in Browser",exact=False).or_(
                        page.get_by_role("link",name="View in Browser",exact=False))
                    chooser.wait_for(state="visible",timeout=10000)
                    require(chooser.count()==1,"unique native browser choice")
                    checkpoint["landing_browser_choice"]=True
                    save()
                    chooser.click(timeout=10000)
                password_field.wait_for(state="visible",timeout=30000)
                require(password_field.count()==1,"ambiguous native password input")
                if login_field.count()==0 or not login_field.is_visible():
                    candidates=form.locator('input:visible:not([disabled]):not([readonly]):not([type]), input[type="text"]:visible:not([disabled]):not([readonly])')
                    require(candidates.count()==1,"ambiguous native login input")
                    login_field=candidates.first
                login_field.wait_for(state="visible",timeout=10000)
                require(login_field.count()==1,"ambiguous native login input")
            finally:
                navigation_state()
                checkpoint.update(login_route=urlsplit(page.url).path=="/login",
                    visible_password_inputs=page.locator('input[type="password"]:visible').count(),
                    visible_text_inputs=page.locator('input[type="text"]:visible').count(),
                    blocked_http_requests=denied,blocked_local=blocked_local)
                save()
            login_field.fill(login["login_id"])
            password_field.fill(login["password"])
            # Submit the native form exactly once, never via a separate API login.
            with page.expect_response(lambda r:r.request.method=="POST" and
                    urlsplit(r.url).netloc==host and urlsplit(r.url).path=="/api/v4/users/login",timeout=30000) as pending_login:
                page.get_by_role("button",name="Log in",exact=True).click(timeout=10000)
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
            if not me.ok or not checkpoint["session_cookie_present"]:
                token=response.headers.get("token")
                require(isinstance(token,str) and 20<=len(token)<=256 and token.isascii()
                        and all(33<=ord(ch)<=126 for ch in token),"native session token missing")
                session_headers={"Authorization":"Bearer "+token}
                # Restore the server-issued session in this disposable loopback
                # browser only; never export the credential or relax the fence.
                ctx.add_cookies([{"name":"MMTOKEN","value":token,"url":origin,
                                  "httpOnly":True,"secure":False,"sameSite":"Lax"}])
                cookie_probe=ctx.request.get(origin+"/api/v4/users/me",timeout=10000,max_redirects=0)
                checkpoint["restored_cookie_http"]=cookie_probe.status
                checkpoint["restored_cookie_identity"]=cookie_probe.ok and cookie_probe.json().get("username")=="laboperator"
                cookie_probe.dispose()
                save()
                if checkpoint["restored_cookie_identity"]:
                    session_headers={}

                me=ctx.request.get(origin+"/api/v4/users/me",headers=session_headers,timeout=10000,max_redirects=0)
                checkpoint["header_session_http"]=me.status
                checkpoint["session_transport"]="NATIVE_LOGIN_HEADER"
            else:
                checkpoint["session_transport"]="NATIVE_COOKIE"
            save()
            require(me.ok and me.json()["username"]=="laboperator","authenticated native identity")
            # Independently validate the web page transport, not only the API context.
            browser_me=page.evaluate("""async () => { const r=await fetch('/api/v4/users/me',{credentials:'same-origin'}); return {status:r.status,username:r.ok?(await r.json()).username:null}; }""")
            checkpoint["browser_session_http"]=browser_me["status"]
            save()
            require(browser_me["status"]==200 and browser_me["username"]=="laboperator","authenticated browser session")
            team=ctx.request.get(origin+"/api/v4/teams/"+binding["team_id"],headers=session_headers,timeout=10000,max_redirects=0)
            channel=ctx.request.get(origin+"/api/v4/channels/"+binding["channel_id"],headers=session_headers,timeout=10000,max_redirects=0)
            checkpoint.update(team_http=team.status,channel_http=channel.status)
            save()
            require(team.ok and channel.ok,"bound team/channel unavailable")
            require(team.json()["name"]=="aiops-lab" and channel.json()["name"]=="incident-lab"
                    and channel.json()["team_id"]==binding["team_id"],"bound channel identity")
            # Verify actual membership before attributing a missing composer to UI selectors.
            uid=me.json()["id"]
            require(isinstance(uid,str) and len(uid)==26 and uid.isascii() and uid.isalnum(),"operator identity format")
            tm=ctx.request.get(origin+"/api/v4/teams/"+binding["team_id"]+"/members/"+uid,headers=session_headers,timeout=10000,max_redirects=0)
            cm=ctx.request.get(origin+"/api/v4/channels/"+binding["channel_id"]+"/members/"+uid,headers=session_headers,timeout=10000,max_redirects=0)
            checkpoint.update(team_membership_http=tm.status,channel_membership_http=cm.status)
            if tm.ok and cm.ok:
                tmember,cmember=tm.json(),cm.json()
                checkpoint.update(team_membership_bound=tmember.get("user_id")==uid and tmember.get("team_id")==binding["team_id"],
                                  channel_membership_bound=cmember.get("user_id")==uid and cmember.get("channel_id")==binding["channel_id"],
                                  channel_user_role="channel_user" in cmember.get("roles","").split(),
                                  channel_admin_role="channel_admin" in cmember.get("roles","").split())
            save()
            require(tm.ok and cm.ok and checkpoint.get("team_membership_bound") and checkpoint.get("channel_membership_bound"),"native operator membership")
            # Inspect only the actual role definitions assigned to this LAB operator.
            # Do not mutate roles or assume membership implies create_post.
            role_names=set()
            for member in (me.json(),tmember,cmember):
                role_names.update(member.get("roles","").split())
            require(len(role_names)<=20 and all(x.isascii() and x.replace("_","").isalnum() and len(x)<=64 for x in role_names),"bounded role names")
            role_checks=[]
            for name in sorted(role_names):
                role=ctx.request.get(origin+"/api/v4/roles/name/"+name,headers=session_headers,timeout=5000,max_redirects=0)
                data=role.json() if role.ok else {}
                role_checks.append({"http":role.status,"identity_bound":data.get("name")==name,
                                    "create_post":data.get("name")==name and "create_post" in data.get("permissions",[])})
                if role.ok and data.get("name")==name:
                    verified_role_names.add(name)
                role.dispose()
            checkpoint["assigned_role_checks"]=role_checks
            checkpoint["assigned_role_create_post_present"]=any(x["create_post"] for x in role_checks)
            save()
            checkpoint["identity_verified"]=True
            save()
            del login
            http_errors={}
            def observe(resp):
                u=urlsplit(resp.url)
                if (u.scheme,u.netloc)==("http",host) and resp.status>=400:
                    kind="api" if u.path.startswith("/api/v4/") else "asset_or_page"
                    # Same-origin error categories, with opaque path components removed.
                    safe={"api","v4","users","me","channels","teams","preferences","posts",
                          "commands","status","plugins","roles","names","view","members","sessions","active",
                          "typing","unread","read","search","ids","profiles","timezone",
                          "client","config","telemetry","analytics","websocket","login",
                          "notify_props","last_activity","custom_status"}
                    shape="/".join(p if p in safe else "*" for p in u.path.strip("/").split("/")[:8])
                    key=kind+":"+str(resp.status)+":"+shape
                    http_errors[key]=http_errors.get(key,0)+1
            page.on("response",observe)
            response=page.goto(origin+"/aiops-lab/channels/incident-lab",wait_until="domcontentloaded",timeout=30000)
            checkpoint["navigation_http"]=response.status if response else None
            save()
            box=page.locator("#post_textbox")
            try:
                require(response is not None and response.ok,"native channel navigation failed")
                try:
                    if historical:
                        from playwright.sync_api import expect
                        expect(page.locator("body")).to_contain_text("Historical Enterprise LAB",timeout=45000)
                        for case in proof["cases"]:
                            for item in (case["run_id"],case["incident_id"],case["verdict"]):
                                expect(page.locator("body")).to_contain_text(item,timeout=45000)
                    else:
                        box.wait_for(state="visible",timeout=45000)
                finally:
                    # Record structural facts only, never page text or form contents.
                    checkpoint["channel_dom"]=page.evaluate("""() => {
                        const visible = s => Array.from(document.querySelectorAll(s))
                            .filter(e => e.getClientRects().length > 0).length;
                        return {
                            root: visible('#root'),
                            legacy_composer: visible('#post_textbox'),
                            textareas: visible('textarea'),
                            editable: visible('[contenteditable=true]'),
                            textboxes: visible('[role=textbox]'),
                            channel_header: visible('#channel-header'),
                            post_list: visible('#post-list'),
                            dialogs: visible('[role=dialog]'),
                            alerts: visible('[role=alert]'),
                            busy: visible('[aria-busy=true]')
                        };
                    }""")
                    save()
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
                checkpoint.update(blocked_http_requests=denied,blocked_local=blocked_local,http_errors=http_errors,
                                  expected_channel_path=urlsplit(page.url).path.rstrip("/")=="/aiops-lab/channels/incident-lab")
                save()
            if historical:
                require(calls==0,"historical capture must not execute a browser command")
                # Expand the native collapsed posts, then capture each dossier separately.
                expand=page.get_by_role("button",name="Show more",exact=True)
                for _ in range(2*len(proof["cases"])+4):
                    if expand.count()==0 or not expand.first.is_visible():
                        break
                    expand.first.click(timeout=5000)
                frames=[]
                for case in proof["cases"]:
                    candidates=page.locator("[id^='post_']").filter(has_text=case["run_id"])
                    # Use the actual post body, not the surrounding channel or composer.
                    candidates=candidates.filter(has_text=case["incident_id"])
                    require(candidates.count()>=1,"historical post not rendered")
                    post=candidates.last
                    post.scroll_into_view_if_needed(timeout=10000)
                    for item in (case["run_id"],case["incident_id"],case["verdict"]):
                        expect(post).to_contain_text(item,timeout=10000)
                    frame=page.screenshot(animations="disabled")
                    require(frame.startswith(b"\x89PNG\r\n\x1a\n"),"historical dossier PNG")
                    frames.append((case["run_id"],frame))

                png=page.screenshot(animations="disabled")
                require(png.startswith(b"\x89PNG\r\n\x1a\n"),"PNG")
                out=root/"capture"
                out.mkdir(exist_ok=False)
                (out/"mattermost-historical-channel.png").write_bytes(png)
                for rid,frame in frames:
                    require(rid.startswith("RUN-") and len(rid)==20 and rid[4:].isalnum(),"run filename")
                    (out/("mattermost-"+rid+".png")).write_bytes(frame)

                (out/"receipt.json").write_text(json.dumps({
                    "classification":"V3_NATIVE_MATTERMOST_HISTORICAL_CHANNEL_CAPTURE",
                    "result":"PASS","source_sha":proof["source_sha"],
                    "historical_source_sha":proof["historical_source_sha"],
                    **provenance,"same_campaign_runtime_verified_at_export":campaign,
                    "run_ids":[c["run_id"] for c in proof["cases"]],
                    "dossier_captures":[{"run_id":rid,"file":"mattermost-"+rid+".png","sha256":hashlib.sha256(frame).hexdigest()} for rid,frame in frames],
                    "historical_only":True,"live_runtime_bound":False,
                    "native_commands_forwarded":0,"ephemeral_browser_command_qualified":False,
                    "capture_sha256":hashlib.sha256(png).hexdigest(),
                    "viewport":[1920,1080],"production_authorized":False},sort_keys=True)+"\n")
                return
            # Use native keyboard input and the actual send control rather than
            # assuming Enter sends (autocomplete and user preferences may intercept it).
            import re
            from playwright.sync_api import expect
            box.click()
            box.fill("")
            box.press_sequentially(command,delay=35)
            expect(box).to_have_value(command,timeout=10000)
            phase="execute"
            send=page.get_by_role("button",name=re.compile(r"^send(?: message)?(?:\\b|$)",re.I)).filter(visible=True)
            checkpoint["native_send_candidates"]=send.count()
            checkpoint["command_input_verified"]=True
            save()
            with page.expect_response(lambda r:r.request.method=="POST" and
                 urlsplit(r.url).netloc==host and urlsplit(r.url).path=="/api/v4/commands/execute",timeout=30000) as pending:
                if send.count()==1:
                    expect(send).to_be_enabled(timeout=10000)
                    checkpoint["submission_control"]="native_send_button"
                    save()
                    send.click()
                else:
                    checkpoint["submission_control"]="keyboard_enter"
                    save()
                    box.press("Enter")
            checkpoint["command_http"]=pending.value.status
            save()
            require(pending.value.ok and calls==1,"native command response")
            phase="view"
            required=[expected["run_id"],expected["incident_id"],expected["verdict"],"DENY"] if historical else [expected["run_id"],expected["incident_id"],"UNKNOWN","DENY"]
            required.extend(x for e in expected["sources"] for x in (e["evidence_id"],e["payload_hash"]))
            from playwright.sync_api import expect
            for item in required:
                expect(page.locator("body")).to_contain_text(item,timeout=45000)
            require("MOCK BACKEND" not in page.locator("body").inner_text(),"mock response rejected")
            png=page.screenshot(animations="disabled")
            require(png.startswith(b"\x89PNG\r\n\x1a\n"),"PNG")
        finally:
            checkpoint.update(command_forwarded=calls,blocked_http_requests=denied,blocked_local=blocked_local)
            save()
            browser.close()
    out=root/"capture"
    out.mkdir(exist_ok=False)
    (out/"mattermost-chatops.png").write_bytes(png)
    (out/"receipt.json").write_text(json.dumps({
        "classification":"V3_NATIVE_MATTERMOST_HISTORY_CAPTURE" if historical else "V3_NATIVE_MATTERMOST_CHATOPS_CAPTURE","result":"PASS",
        "historical_only":historical,"live_runtime_bound":False if historical else True,
        "source_sha":proof["source_sha"],"run_id":expected["run_id"],"incident_id":expected["incident_id"],
        "evidence_count":len(expected["sources"]),"viewport":[1920,1080],
        "capture_sha256":hashlib.sha256(png).hexdigest(),"native_commands_forwarded":calls,
        "blocked_http_requests":denied,"production_authorized":False},sort_keys=True)+"\n")

if __name__=="__main__":
    main()
