"""Read-only Chromium proof on the real GAMMA and Temporal UI for one E17 Run.

Selectors reuse the qualified poc-e17-gamma-browser.py journey; Temporal HTTP
history and route reuse the E32 native receiver capture. No mocked response,
operator authentication claim, raw database access, or browser action command.
"""
import base64
import http.client
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


PHASE="INPUT"
CAPTURES=[]
BLOCKED=[]
WRITES=[]
ERRORS=[]
MODE=None
PINS={}
NAVIGATION_CODE=None


def phase(value):
    global PHASE
    PHASE=value


def select_gamma_verify(page,rid):
    """Select the bound Run via the existing action, then reveal the read-only panel."""
    page.locator("#overview-verify-open").click()
    expect(page.locator("#e17-original")).to_have_value(rid)
    section=page.locator("#e17-recovery")
    if not section.is_visible():
        # Current GAMMA hides the technical sections until user navigation.
        # The overview button binds the Run but does not open that disclosure.
        menu=page.locator("header details").first
        if menu.get_attribute("open") is None:
            menu.locator("summary").click()
        menu.get_by_role("link",name="Measured E17 recovery",exact=True).click()
    expect(section).to_be_visible(timeout=10000)
    expect(page.locator("#e17-original")).to_have_value(rid)
    expect(page.locator("#e17-catalog-read")).to_be_visible(timeout=10000)


def main():
    global MODE,PINS,NAVIGATION_CODE
    raw=sys.stdin.buffer.read(65537)
    require(0<len(raw)<=65536,"bounded proof required")
    p=json.loads(raw)
    require(Path("/lab/source-sha").read_text().strip()==p["source_sha"],"foreign browser source")
    rid,other,native=p["run_id"],p["comparison_run_id"],p["temporal"]["temporal_run_id"]
    require(all(re.fullmatch(r"RUN-[A-F0-9]{16}",v) for v in (rid,other)) and rid!=other
            and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",native),"foreign proof identity")
    MODE=p["console"]
    require(MODE in ("gamma","temporal"),"explicit console required")
    PINS={"source_sha":p["source_sha"],"run_id":rid}
    # Each Chromium process owns the exact loopback of its verified service.
    host="127.0.0.1"
    origin="http://"+host+":8080"
    # Preserve the installed ContainerLabHandler Host/Origin fence.
    gamma="http://127.0.0.1:18080"
    prefix="/api/v1/namespaces/default/workflows/"+rid

    def get(path):
        c=http.client.HTTPConnection(host,8080,timeout=5)
        try:
            c.request("GET",path)
            response=c.getresponse()
            raw=response.read(8388609)
            require(response.status==200 and len(raw)<=8388608,"native UI GET refused")
            return json.loads(raw)
        finally:
            c.close()

    def norm(s):
        return re.sub(r"[^a-z0-9]","",s.lower()).removeprefix("eventtype")

    def verify_temporal():
        info=get(prefix)["workflowExecutionInfo"]
        require(info["execution"]=={"workflowId":rid,"runId":native}
                and info["type"]["name"]=="E17ProductRecoveryWorkflow"
                and info["status"] in ("WORKFLOW_EXECUTION_STATUS_COMPLETED","Completed"),"foreign workflow")
        try:
            history=get(prefix+"/history?execution.runId="+native)
        except ValueError:
            history=get(prefix+"/executions/"+native+"/history")
        rows=[(int(e["eventId"]),norm(e["eventType"])) for e in history["history"]["events"]]
        require(not history.get("nextPageToken") and rows==[(e["event_id"],norm(e["event_type"])) for e in p["temporal"]["events"]],
                "UI history differs from native SDK projection")

    if MODE=="temporal":
        phase("TEMPORAL_API_PRECHECK")
        for attempt in range(25):
            try:
                verify_temporal()
                break
            except (OSError,ValueError,KeyError):
                if attempt==24:
                    raise
                time.sleep(2)
    

    captures,blocked,writes,errors=CAPTURES,BLOCKED,WRITES,ERRORS
    phase("CHROMIUM_LAUNCH")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                                    locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
            def fence(route):
                q=route.request
                u=urlsplit(q.url)
                local=(u.scheme,u.netloc)==("http","127.0.0.1:"+("18080" if MODE=="gamma" else "8080"))
                if local and q.method in ("GET","HEAD"):
                    route.continue_()
                else:
                    blocked.append(q.method)
                    if local:
                        writes.append(q.method)
                    route.abort()
            ctx.route("**/*",fence)
            ctx.route_web_socket("**/*",lambda ws:ws.close())
            page=ctx.new_page()
            page.on("pageerror",lambda e:errors.append(type(e).__name__))

            def capture(name,selector=None):
                if selector:
                    page.locator(selector).scroll_into_view_if_needed(timeout=10000)
                png=page.screenshot(animations="disabled",timeout=30000)
                require(len(png)<=2500000,"capture too large")
                captures.append({"file":name,"viewport":[page.viewport_size["width"],page.viewport_size["height"]],
                                 "png":base64.b64encode(png).decode()})

            if MODE=="gamma":
                phase("GAMMA_NAVIGATION")
                # Exact loopback Host must work; the service DNS Host must remain denied.
                conn=http.client.HTTPConnection("127.0.0.1",18080,timeout=5)
                try:
                    conn.request("GET","/",headers={"Host":"gamma:18080"})
                    denied=conn.getresponse()
                    require(denied.status==403,"GAMMA Host guard not enforced")
                    denied.read(4096)
                finally:
                    conn.close()
                response=page.goto(gamma,wait_until="domcontentloaded",timeout=30000)
                require(response is not None and response.ok,"GAMMA unavailable")
                phase("GAMMA_CATALOGUE")
                page.locator("#overview-persisted-refresh").click()
                expect(page.locator("#overview-persisted-status")).to_contain_text("persisted DEMO runs",timeout=30000)
                page.locator("#overview-persisted").select_option(rid)
                page.locator("#overview-persisted-open").click()
                expect(page.locator("#overview-content")).to_be_visible(timeout=30000)
                phase("GAMMA_CONTEXT")
                for identity in (rid,p["incident_id"]):
                    expect(page.locator("#overview-identity")).to_contain_text(identity)
                for ref in p["original_evidence"]:
                    expect(page.locator("#overview-evidence")).to_contain_text(ref["evidence_id"]+" · "+ref["payload_hash"])
                page.get_by_text("Evidence identifiers and SHA-256",exact=True).evaluate("(e)=>e.parentElement.open=true")
                phase("GAMMA_CONTEXT_CAPTURE")
                capture("gamma-context-1920x1080.png","#overview-content")
                phase("GAMMA_VERIFY_SELECTION")
                select_gamma_verify(page,rid)
                page.locator("#e17-catalog-read").click()
                expect(page.locator("#e17-catalog-state")).to_contain_text("distinct candidates",timeout=30000)
                page.locator("#e17-catalog-choice").select_option(other)
                expect(page.locator("#e17-comparison")).to_have_value(other)
                phase("GAMMA_VERIFY_READBACK")
                with page.expect_response(lambda r:"/api/v1/e17/recovery?" in r.url,timeout=45000) as reply:
                    page.locator("#e17-read").click()
                response=reply.value
                require(response.status==200 and response.json()["worker"]["action_receipt_sha256"]==p["action_receipt_sha256"],
                        "GAMMA receipt mismatch")
                expect(page.locator("#e17-state")).to_have_text("RECOVERED — server-verified synthetic lab measurements / DENY",timeout=45000)
                for field,key in (("baseline","baseline_ms"),("incident","incident_ms"),("after","recovery_ms")):
                    expect(page.locator("#e17-"+field)).to_have_text(f"{p['measurements'][key]:.3f} ms")
                for value in (rid,other,p["action_receipt_id"],p["action_receipt_sha256"]):
                    expect(page.locator("#e17-proof")).to_contain_text(value)
                expect(page.locator("#e17-chart")).to_be_visible()
                phase("GAMMA_VERIFY_CAPTURE")
                capture("gamma-verify-1920x1080.png","#e17-recovery")
                page.set_viewport_size({"width":1440,"height":900})
                capture("gamma-verify-1440x900.png","#e17-recovery")
                page.set_viewport_size({"width":1920,"height":1080})
            else:
                phase("TEMPORAL_UI_NAVIGATION")
                path="/namespaces/default/workflows/"+rid+"/"+native+"/history"
                try:
                    response=page.goto(origin+path,wait_until="domcontentloaded",timeout=30000)
                except Exception as exc:
                    match=re.search(r"net::(ERR_[A-Z0-9_]+)",str(exc))
                    allowed={"ERR_ABORTED","ERR_CONNECTION_REFUSED","ERR_CONNECTION_RESET","ERR_NAME_NOT_RESOLVED","ERR_TIMED_OUT","ERR_FAILED","ERR_BLOCKED_BY_CLIENT","ERR_EMPTY_RESPONSE","ERR_ADDRESS_UNREACHABLE"}
                    NAVIGATION_CODE=match[1] if match and match[1] in allowed else "OTHER"
                    raise
                NAVIGATION_CODE="HTTP_"+str(response.status) if response is not None else "NO_RESPONSE"
                require(response is not None and response.ok and urlsplit(page.url).path==path,"foreign native UI")
                # Native Playwright locators, not an injected page evaluation.
                phase("TEMPORAL_UI_DOM_IDENTITY")
                expect(page.locator("body")).to_contain_text(rid,use_inner_text=True,timeout=30000)
                phase("TEMPORAL_UI_DOM_TERMINAL")
                expect(page.locator("body")).to_contain_text(
                    re.compile(r"workflow[\s_-]*execution[\s_-]*completed",re.IGNORECASE),
                    use_inner_text=True,timeout=30000)
                phase("TEMPORAL_UI_CAPTURE")
                capture("temporal-history-1920x1080.png")
            require(not writes and not errors,"browser write or page error")
        finally:
            browser.close()
    phase("FINAL_READBACK")
    if MODE=="temporal":
        verify_temporal()
    print(json.dumps({"result":"PASS","phase":"FINAL_READBACK","console":MODE,**PINS,"captures":captures,"same_origin_write_attempts":len(writes),
                      "blocked_background_requests":len(blocked),"navigation_code":NAVIGATION_CODE,"production_authorized":False}))


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        # Never publish exception messages or raw browser output. Partial PNGs
        # are retained only if the read-only fence held and no page error occurred.
        kind=type(exc).__name__
        if kind not in {"ValueError","AssertionError","TimeoutError","Error","OSError","KeyError","TypeError","RuntimeError","ConnectionRefusedError"}:
            kind="OTHER"
        print(json.dumps({"result":"FAIL","phase":PHASE,"error_type":kind,"console":MODE,**PINS,"navigation_code":NAVIGATION_CODE,
                          "captures":CAPTURES if not WRITES and not ERRORS else [],
                          "same_origin_write_attempts":len(WRITES),
                          "blocked_background_requests":len(BLOCKED),
                          "production_authorized":False}),flush=True)
