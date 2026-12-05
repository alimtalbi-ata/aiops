"""Chromium on real persisted source LAB cases, without HTTP response fixtures.

Run only after the six episodes and successful global restart replay, in a
separate nonroot container on the internal backend. No mutation credentials.
"""
from pathlib import Path
from copy import deepcopy
import hashlib,json,os,re,sys,threading
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
from http_demo import server
from enterprise_proxy_gamma_history import deployment_catalog
from enterprise_clock import EnterpriseClock
from enterprise_proxy_archive import ROOTS
from enterprise_proxy_product_worker_campaign import local_relays
from enterprise_proxy_restart_replay import hashes
from core_read import read_catalog
from lab_enterprise_component_proxies import digest,require


def capture_noc_catalogue(page, inventory, expected_runs, sha, output):
    """Native readback only: preserve the qualified per-Run capture inventory."""
    items=inventory["items"]
    runs={item["run_id"] for item in items}
    require(len(runs)==len(items) and expected_runs<=runs,"NOC catalogue scope")
    expect(page.locator("#overview-persisted-status")).to_contain_text(
        f"{len(items)} persisted DEMO runs")
    options=page.locator("#overview-persisted option").evaluate_all(
        "(options)=>options.map(o=>o.value).filter(Boolean)")
    require(len(options)==len(runs) and set(options)==runs,"NOC selector inventory")
    rows=page.locator("#queue-view tbody tr")
    expect(rows).to_have_count(len(items))
    # Read actual table cells, not a loose substring or the selector alone.
    observed=rows.evaluate_all("""rows=>rows.map(r=>({
        run_id:r.cells[1].querySelector('small').textContent,
        incident_id:r.cells[1].querySelector('strong').textContent,
        severity:r.cells[0].textContent,
        status:r.cells[2].textContent,
        created_at:r.cells[3].textContent
    }))""")
    expected={x["run_id"]:{k:x[k] for k in
              ("run_id","incident_id","severity","status","created_at")} for x in items}
    require(len(observed)==len(expected) and
            {x["run_id"]:x for x in observed}==expected,"NOC table identity and state")
    target=output/"noc-catalogue"
    target.mkdir(mode=0o700)
    captures=[]
    def shot(name):
        p=target/name
        page.screenshot(path=str(p),animations="disabled",scale="css")
        captures.append({"file":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
    page.locator("#operator-overview").evaluate("(el)=>el.scrollIntoView({block:'start'})")
    first=rows.first.bounding_box()
    require(first is not None and first["y"]>=0 and first["y"]+first["height"]<=1080,
            "first incident outside desktop viewport")
    shot("noc-queue-1920x1080.png")
    board=page.locator(".gamma-noc-board")
    board_state="NOT_AVAILABLE_ON_SOURCE_UI"
    if board.count():
        require(board.count()==1,"unique NOC board")
        open_items=[x for x in items if x["status"] not in ("RESOLVED","FAILED","CANCELLED")]
        counts=[len(items),len({x["incident_id"] for x in items}),len(open_items),
                sum(x["severity"] in ("P1","P2") for x in open_items),
                sum(x["status"] in ("WAITING","BLOCKED") for x in open_items)]
        expect(board.locator("#noc-summary strong")).to_have_text([str(n) for n in counts])
        lifecycle=("CREATED","RUNNING","WAITING","BLOCKED","RESOLVED","FAILED","CANCELLED")
        priorities=("P1","P2","P3","P4","UNKNOWN")
        for selector,labels,records,key in (
                ("#noc-lifecycle",lifecycle,items,"status"),
                ("#noc-priority",priorities,open_items,"severity")):
            expect(board.locator(selector+" .gamma-noc-bar-row > span")).to_have_text(list(labels))
            expect(board.locator(selector+" .gamma-noc-bar-row > strong")).to_have_text(
                [str(sum(x[key]==label for x in records)) for label in labels])
        expect(board.locator("#noc-read-state")).to_contain_text("snapshot")
        board.evaluate("(el)=>el.scrollIntoView({block:'start'})")
        bounds=board.bounding_box()
        require(bounds is not None and bounds["y"]>=0 and bounds["y"]+bounds["height"]<=1080,
                "NOC summary outside desktop viewport")
        shot("noc-summary-1920x1080.png")
        board_state="PASS_NATIVE_COUNTS"
    # Retain exact bounded DEMO catalogue so the digest and rendered counts
    # can be recomputed offline without a database or new incident execution.
    (target/"catalogue.json").write_text(json.dumps(inventory,sort_keys=True,indent=2)+"\n")
    receipt={"classification":"HISTORICAL_NATIVE_NOC_CATALOGUE_READBACK",
             "source_sha":sha,"viewport":[1920,1080],"catalogue_sha256":digest(inventory),
             "catalogue_runs":sorted(runs),"campaign_runs":sorted(expected_runs),
             "bounded":inventory["bounded"],"truncated":inventory["truncated"],
             "summary_state":board_state,"captures":captures,"production_authorized":False}
    (target/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")


def qualify(report_path,restart_path,output):
    require(os.environ.get("ENTERPRISE_PROXY_REPLAY_ONLY")=="1"
            and os.getuid()==1000 and not any(k in os.environ for k in (
                "V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN","V3_ENTERPRISE_PROXY_READBACK_TOKEN","ENTERPRISE_PROXY_OWNER_INTERNAL_LAB")),
            "historical browser LAB only")
    sha=os.environ["V3_CLIENT_SOURCE_SHA"];token=os.environ["V3_LAB_TOKEN"]
    require(re.fullmatch(r"[a-f0-9]{40}",sha) and re.fullmatch(r"[a-f0-9]{64}",token),"source scope")
    report=json.loads(report_path.read_text());restart=json.loads(restart_path.read_text())
    require(report["source_sha"]==sha and report["result"]=="PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON"
            and report["production_authorized"] is False and restart["result"]=="PASS"
            and restart["service_restart_qualified"] is True and restart["owner_and_models_stopped"] is True
            and restart["replay"]["source_sha"]==sha and restart["replay"]["publication_sha256"]==digest(report),
            "exact successful prior campaign and restart required")
    root=Path("/state/enterprise-proxy");cases=report["cases"]
    require(len(cases)==6 and all(c["result"]=="PASS" for c in cases),"six complete dossiers")
    before=hashes(root,cases)
    require(before==restart["replay"]["database_sha256"],"journal changed after restart")
    cp,tp,ep=18110,18111,18112
    catalog=deployment_catalog(root,source_sha=sha,token=token)
    inventory=read_catalog(cp,token)
    expected_runs={r for c in cases for r in (c["run_id"],c["comparison"]["comparison_run_id"])}
    require(len(expected_runs)==12 and expected_runs<={x["run_id"] for x in inventory["items"]},"catalogue scope")
    require(output.is_dir() and not output.is_symlink() and not any(output.iterdir()),"fresh output directory")
    records=[];views=((1366,768),(1440,900),(1600,1000),(1920,1080))
    with server(core_config=(cp,token,cases[0]["run_id"]),
                context_config=(tp,ep,ROOTS[cases[0]["incident_type"]],cases[0]["comparison"]["original_incident_id"]),
                enterprise_clock=EnterpriseClock.open_historical(root),enterprise_proxy_history=catalog) as http:
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        base=f"http://127.0.0.1:{http.server_port}"
        try:
            require(http.ai_runtime is None,"models unavailable")
            from http.client import HTTPConnection
            for method,path in (("GET","/api/v1/demo?simulate=1"),("POST","/api/v1/hitl/dynamic/request")):
                conn=HTTPConnection("127.0.0.1",http.server_port,timeout=5)
                try:
                    conn.request(method,path)
                    response=conn.getresponse()
                    require(response.status==403 and json.loads(response.read())["production_authorized"] is False,
                            "historical HTTP route fence")
                finally:conn.close()
            with sync_playwright() as pw:
                browser=pw.chromium.launch(headless=True)
                try:
                    for width,height in views:
                        page=browser.new_page(viewport={"width":width,"height":height},device_scale_factor=1)
                        requests=[];errors=[]
                        page.on("request",lambda req:requests.append((req.method,req.url,req.post_data)))
                        page.on("pageerror",lambda err:errors.append(str(err)))
                        page.goto(base+"/",wait_until="domcontentloaded")
                        with page.expect_response(lambda response:response.url==base+"/api/v1/incident-catalog") as loaded:
                            page.locator("#overview-persisted-refresh").click()
                        response=loaded.value
                        require(response.ok and response.json()==inventory,"real catalogue response")
                        if (width,height)==(1920,1080):
                            capture_noc_catalogue(page,inventory,expected_runs,sha,output)
                        for n,case in enumerate(cases):
                            rid=case["run_id"];expected=case["comparison"];verdict=expected["component_verdict"]
                            page.locator("#overview-persisted").select_option(rid)
                            button=page.locator("#overview-enterprise-history-read")
                            result=page.locator("#overview-enterprise-history-result")
                            expect(result).to_be_empty()
                            with page.expect_response(lambda response:response.url==base+"/api/v1/incident-context/dynamic?run_id="+rid,timeout=60000) as opened:
                                page.locator("#overview-persisted-open").click()
                            context=opened.value
                            require(context.ok and context.json()["historical_proxy_only"] is True
                                    and context.json()["core"]["run"]["run_id"]==rid,"real original context")
                            expect(button).to_be_enabled(timeout=60000)
                            for control in ("overview-policy-request","overview-hitl-open","dynamic-hitl-request",
                                            "dynamic-hitl-approve","dynamic-hitl-deny","simulate-dynamic-context",
                                            "load-enterprise","overview-ai-add","overview-timeline-open",
                                            "overview-verify-open","overview-journey-read","overview-autonomy-read",
                                            "overview-component-read","overview-preaction-read","overview-enterprise-proxy-read",
                                            "e17-op-submit"):
                                expect(page.locator("#"+control)).to_be_disabled()
                            expect(page.locator("#overview-memory-read")).to_be_enabled()
                            expect(page.locator("#overview-policy")).to_have_text("Historical dossier — read only / DENY")
                            expect(page.locator("#overview-identity")).to_contain_text(rid)
                            stem=f"{n+1:02d}-{case['incident_type'].lower()}-{verdict.lower()}-{width}x{height}"
                            expect(page.locator("#overview-measured-outcome")).to_have_text("NOT_READ")
                            with page.expect_response(lambda response:response.url==base+"/api/v1/enterprise-proxy/history",timeout=60000) as dossier:
                                button.click()
                            actual=dossier.value
                            require(actual.ok,"real historical API response")
                            body=actual.json();v=body["verify"]
                            require(body["run_id"]==rid and body["comparison_run_id"]==expected["comparison_run_id"]
                                    and body["comparison_sha256"]==expected["comparison_sha256"]
                                    and v["sha256"]==case["verify"]["receipt_sha256"] and v["verdict"]==verdict
                                    and body["intervention"]["sha256"]==digest(case["action"])
                                    and body["admission_id"]==case["admission_id"]
                                    and body["original_evidence"]==expected["original_evidence"]
                                    and body["comparison_evidence"]==expected["comparison_evidence"]
                                    and digest({k:x for k,x in body.items() if k!="dossier_sha256"})==body["dossier_sha256"]
                                    and body["production_authorized"] is False and body["action_authorized"] is False,
                                    "dossier does not match persisted campaign")
                            expect(page.locator("#overview-enterprise-history-state")).to_contain_text("Verified historical dossier / DENY",timeout=60000)
                            expect(result.locator(".gamma-history-verdict")).to_have_text(verdict+" · measured LAB outcome")
                            expect(result.locator(".gamma-history-probe")).to_have_count(15)
                            expect(result.locator('.gamma-history-probe[data-success="true"]')).to_have_count(10 if verdict=="RECOVERED" else 5)
                            expect(result).to_contain_text("4 original + 3 comparison Evidence")
                            expect(page.locator("#overview-measured-outcome")).to_have_text(verdict)
                            expect(page.locator("#overview-core-status")).to_have_text(context.json()["core"]["run"]["status"])
                            with page.expect_response(lambda response:response.url==base+"/api/v1/resolution-memory?run_id="+rid,timeout=60000) as memory:
                                page.locator("#overview-memory-read").click()
                            learned=memory.value
                            require(learned.ok,"real historical Learn response")
                            expected_cases=[{"case":case["learn"]["record"],"case_sha256":case["learn"]["case_sha256"]}] if verdict=="RECOVERED" else []
                            require(learned.json()["cases"]==expected_cases,"historical Learn mismatch")
                            expect(page.locator("#overview-memory-state")).to_contain_text("1 local historical reference" if expected_cases else "No local measured resolution reference")
                            if expected_cases:
                                expect(page.locator("#overview-memory-cases")).to_contain_text("5/5 → 0/5 → 5/5")
                            else:
                                expect(page.locator("#overview-memory-cases")).to_be_empty()
                            panel=output/(stem+"-dossier.png")
                            page.locator("#overview-enterprise-history-panel").screenshot(path=str(panel))
                            learn_capture=output/(stem+"-learn.png")
                            page.locator("section[aria-label='Measured resolution memory']").screenshot(path=str(learn_capture))
                            overview=output/(stem+"-overview.png")
                            page.locator(".gamma-studio-context .overview-kpis").scroll_into_view_if_needed()
                            page.screenshot(path=str(overview))
                            records.append({"run_id":rid,"comparison_run_id":body["comparison_run_id"],
                                "dossier_sha256":body["dossier_sha256"],"verdict":verdict,"viewport":[width,height],
                                "learn_case_sha256":expected_cases[0]["case_sha256"] if expected_cases else None,
                                "captures":[{"file":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for p in (overview,panel,learn_capture)]})
                        require(not errors,"browser script errors")
                        posts=[(url,json.loads(data)) for method,url,data in requests if method=="POST"]
                        require(posts==[(base+"/api/v1/enterprise-proxy/history",{"run_id":c["run_id"]}) for c in cases],
                                "unexpected browser mutation or request")
                        memory_gets=[url for method,url,_ in requests if method=="GET" and "/api/v1/resolution-memory?" in url]
                        require(memory_gets==[base+"/api/v1/resolution-memory?run_id="+c["run_id"] for c in cases],"unexpected Learn reads")
                        require(all(urlsplit(url).netloc==urlsplit(base).netloc for _,url,_ in requests if url.startswith(("http:","https:"))),"external browser request")
                        page.close()
                finally:browser.close()
        finally:http.shutdown();thread.join(5)
    require(len(records)==24 and len(list(output.glob("*.png")))==72,"capture inventory")
    require(hashes(root,cases)==before and read_catalog(cp,token)==inventory,"historical browser changed persisted data")
    receipt={"classification":"SOURCE_ENTERPRISE_PROXY_GAMMA_POST_RESTART_BROWSER","source_sha":sha,"result":"PASS",
             "cases":records,"runs":12,"evidence":42,"desktop_viewports":4,"captures":72,
             "learn_positive_reads":sum(r["learn_case_sha256"] is not None for r in records),
             "learn_negative_reads":sum(r["learn_case_sha256"] is None for r in records),
             "database_sha256":before,"no_response_fixtures":True,"production_authorized":False,
             "new_inferences_by_browser":0,"new_submissions_by_browser":0,"new_actions_by_browser":0}
    (output/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    print(json.dumps({k:v for k,v in receipt.items() if k not in ("cases","database_sha256")},sort_keys=True))


if __name__=="__main__":
    require(len(sys.argv)==4,"campaign report, restart receipt and output directory required")
    with local_relays(False):
        qualify(*(Path(x) for x in sys.argv[1:]))
