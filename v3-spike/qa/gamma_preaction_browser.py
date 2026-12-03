"""Actual GAMMA E32 desktop journey with real persisted model receipts.

Use the product HTML and HTTP server, no model provider, no UI response mocks.
"""
import hashlib
import json
import os
import struct
import subprocess
import threading
from contextlib import closing
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from dependency_component_archive import digest, require
from enterprise_clock import EnterpriseClock
from multidomain_capacity_persistence import port
from http_demo import server

def qualify(prior, out):
    require(os.environ.get("GITHUB_ACTIONS")=="true"
            and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("V3_ROOT")=="/tmp/aiops-v3-ci","disposable hosted LAB required")
    sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    saved=json.loads(Path(prior).read_text())
    require(sha==os.environ.get("GITHUB_SHA")==saved["source_sha"]
            and saved["result"]=="PASS_INTEGRATED_ADVISORY_ONLY" and len(saved["cases"])==4,
            "source or report mismatch")
    records=[case["record"] for case in saved["cases"]]
    require(len({r["binding"]["run_id"] for r in records})==len({r["review_id"] for r in records})==4,
            "duplicate review identity")
    clock=EnterpriseClock(os.environ["V3_ROOT"])
    def ledger_state():
        with closing(clock.connect()) as db:
            db.execute("PRAGMA query_only=ON")
            return {table:[list(row) for row in db.execute("SELECT * FROM "+table+" ORDER BY 1")]
                    for table in ("ai_preaction_reviews","ai_preaction_attempts")}
    before=ledger_state()
    require(all(len(rows)==4 for rows in before.values()),"unexpected ledger cardinality")
    cp,tp,ep,pp=port("core",810),port("twin",811),port("evidence",812),port("policy",813)
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    views=[];blocked=[];requests=[]
    report={"classification":"V3_E32_ACTUAL_DESKTOP_READBACK","source_sha":sha,"result":"INCOMPLETE",
            "viewport":{"width":1600,"height":1000},"views":views,"inference_performed":False,
            "production_authorized":False,"action_authorized":False}
    def save():
        path=out/"browser-report.json"
        tmp=path.with_suffix(".tmp")
        tmp.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
        tmp.replace(path)
    def capture(page,name):
        shot=out/name
        page.screenshot(path=str(shot),animations="disabled")
        raw=shot.read_bytes()
        require(raw[:8]==b"\x89PNG\r\n\x1a\n" and struct.unpack(">II",raw[16:24])==(1600,1000),"wrong screenshot dimensions")
        return {"screenshot":name,"screenshot_sha256":hashlib.sha256(raw).hexdigest()}
    save()
    with server(core_config=(cp,os.environ["V3_LAB_TOKEN"],"RUN-CI-CONTEXT"),
                context_config=(tp,ep,"NODE-CI-ROOT","INC-CI-CONTEXT"),
                policy_port=pp,enterprise_clock=clock) as http:
        require(http.ai_runtime is None,"model runtime must not be configured")
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        origin=f"http://127.0.0.1:{http.server_port}"
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch()
                try:
                    page=browser.new_page(viewport=report["viewport"],device_scale_factor=1,service_workers="block")
                    def fence(route):
                        req=route.request
                        if req.url.startswith(origin+"/") and (req.method=="GET" or
                                (req.method=="POST" and req.url==origin+"/api/v1/dependency/preaction-readback")):
                            if req.method=="POST":requests.append(req.post_data_json)
                            route.continue_()
                        else:
                            blocked.append([req.method,req.url]);route.abort()
                    page.route("**/*",fence)
                    page.goto(origin+"/")
                    page.locator("#overview-persisted-refresh").click()
                    expect(page.locator("#overview-persisted-status")).to_contain_text("persisted DEMO runs",timeout=30000)
                    selected=page.locator("#overview-persisted")
                    report["catalogue"]=capture(page,"e32-catalogue.png");save()
                    for i,record in enumerate(records):
                        rid=record["binding"]["run_id"];assessment=record["assessment"]
                        selected.select_option(rid)
                        expect(page.locator("#overview-preaction-result")).to_be_empty()
                        expect(page.locator("#overview-preaction-read")).to_be_disabled()
                        page.locator("#overview-persisted-open").click()
                        expect(page.locator("#overview-identity")).to_contain_text(rid,timeout=30000)
                        expect(page.locator("#overview-preaction-read")).to_be_enabled()
                        with page.expect_response(lambda r:r.url==origin+"/api/v1/dependency/preaction-readback") as response:
                            page.locator("#overview-preaction-read").click()
                        expected={"classification":"SYNTHETIC_GAMMA_E32_READBACK",
                                  "inference_performed":False,"historical_only":True,**record}
                        require(response.value.ok and response.value.json()==expected,"browser receipt differs from persisted review")
                        expect(page.locator("#overview-preaction-state")).to_contain_text("HISTORICAL / DENY",timeout=30000)
                        cards=page.locator("#overview-preaction-result")
                        for value in (assessment["state"],record["review_id"],"RCA UNKNOWN","No live freshness","Worker not verified","Learn not eligible"):
                            expect(cards).to_contain_text(value)
                        for invocation in assessment["invocations"]:
                            expect(cards).to_contain_text(invocation["model"])
                            expect(cards).to_contain_text(invocation["status"])
                            expect(cards).to_contain_text(format(invocation["latency_ms"]/1000,".2f")+" s")
                            if invocation["total_tokens"] is not None:
                                expect(cards).to_contain_text(str(invocation["total_tokens"])+" tokens")
                        for ref in record["binding"]["bindings"].values():
                            expect(cards).to_contain_text(ref["evidence_id"])
                        require(requests[-1]=={"run_id":rid},"readback did not use selected Run")
                        page.locator("#overview-preaction-panel").evaluate("(el)=>el.scrollIntoView({block:'start'})")
                        shot=capture(page,"e32-"+rid+".png")
                        views.append({"run_id":rid,"review_id":record["review_id"],"state":assessment["state"],
                                      "response_sha256":digest(expected),**shot});save()
                    require(requests==[{"run_id":r["binding"]["run_id"]} for r in records] and not blocked,
                            "unexpected browser request")
                finally:browser.close()
        finally:
            http.shutdown();thread.join(10)
            require(not thread.is_alive(),"HTTP server did not stop")
    require(before==ledger_state(),"browser readback mutated ledger")
    require(len({v["screenshot_sha256"] for v in views})==4,"duplicate captures")
    report.update(result="PASS_ACTUAL_DESKTOP_READBACK_ONLY",lookup_count=4,ledger_unchanged=True,
                  ledger_sha256=digest(before),model_runtime_configured=False,blocked_requests=blocked)
    save()

if __name__=="__main__":
    import sys
    require(len(sys.argv)==3,"expected readback report and screenshot directory")
    qualify(sys.argv[1],sys.argv[2])
