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
from enterprise_episode_report_contract import validate_report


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
    profile=os.environ.get("V3_ENTERPRISE_CAMPAIGN_PROFILE","historical-six")
    counts=validate_report(report,profile,sha)
    require(restart["replay"]["campaign_profile"]==profile,"replay profile mismatch")
    root=Path("/state/enterprise-proxy");cases=report["cases"]
    before=hashes(root,cases)
    require(before==restart["replay"]["database_sha256"],"journal changed after restart")
    cp,tp,ep=18110,18111,18112
    catalog=deployment_catalog(root,source_sha=sha,token=token)
    inventory=read_catalog(cp,token)
    expected_runs={r for c in cases for r in (c["run_id"],c["comparison"]["comparison_run_id"])}
    require(len(expected_runs)==counts["runs"] and expected_runs<={x["run_id"] for x in inventory["items"]},"catalogue scope")
    require(output.is_dir() and not output.is_symlink() and not any(output.iterdir()),"fresh output directory")
    comparative_media=[]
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
                        # One comparison at the primary demo resolution; retain the existing capture contract.
                        comparison_runs=[]
                        if (width,height)==(1920,1080):
                            page.locator("#overview-comparison-refresh").click()
                            selector=page.locator("#overview-comparison-runs")
                            requested={c["run_id"] for c in cases}
                            comparison_runs=selector.locator("option").evaluate_all(
                                "(options, ids) => options.map(o=>o.value).filter(v=>ids.includes(v))",
                                sorted(requested))
                            require(set(comparison_runs)==requested,"comparison catalogue")
                            selector.select_option(comparison_runs)
                            with page.expect_response(lambda response:response.url==base+"/api/v1/enterprise-proxy/comparison",timeout=120000) as compared:
                                page.locator("#overview-comparison-read").click()
                            require(compared.value.ok,"real historical comparison")
                            summary=compared.value.json()
                            require(summary==catalog.comparison(comparison_runs),"comparison catalogue binding")
                            panel=page.locator("#overview-comparison-result")
                            expect(panel).to_be_visible(timeout=120000)
                            expect(panel.locator("tbody tr")).to_have_count(len(cases))
                            for case in cases:
                                row=panel.locator("tbody tr").filter(has_text=case["run_id"])
                                expect(row).to_contain_text(case["comparison"]["component_verdict"])
                                expect(row).to_contain_text("5/5 (100%)")
                                expect(row).to_contain_text("0/5 (0%)")
                                expect(row.locator("td").nth(3)).to_have_text(
                                    "5/5 (100%)" if case["comparison"]["component_verdict"]=="RECOVERED" else "0/5 (0%)")
                            cards=panel.locator(".gamma-comparison-intelligence article")
                            expect(cards).to_have_count(len(cases))
                            from statistics import median
                            source_calls={role:[] for role in ("ANALYST","CRITIC")}
                            fields=("prompt_tokens","completion_tokens","request_count","retry_count","request_bytes","prompt_version","usage_source","ttft_ms","provider_identity_attested")
                            for entry in summary["rows"]:
                                dossier=catalog.snapshot(entry["run_id"])
                                card=cards.filter(has_text=entry["run_id"])
                                expect(card).to_have_count(1)
                                require(entry["dossier_sha256"]==dossier["dossier_sha256"],"comparison dossier binding")
                                require(entry["diagnostic"]["state"]==dossier["diagnostic"]["state"]
                                        and entry["diagnostic"]["root_cause"]==dossier["diagnostic"]["root_cause"],"diagnostic binding")
                                for call in dossier["diagnostic"]["invocations"]:
                                    expect(card).to_contain_text(call["role"]+" · "+call["model"])
                                    expect(card).to_contain_text(call["status"])
                                    expect(card).to_contain_text("Tokens unavailable" if call["total_tokens"] is None else str(call["total_tokens"])+" tokens")
                                for call in dossier["diagnostic"]["invocations"]:
                                    exposed=next(m for m in entry["diagnostic"]["invocations"] if m["role"]==call["role"])
                                    require(all(exposed[k]==call.get(k) for k in fields+("model","status","latency_ms","total_tokens")),"native telemetry binding")
                                    source_calls[call["role"]].append(call)
                                    model=card.locator(".overview-kpis > div").filter(has=page.get_by_text(call["role"]+" · "+call["model"],exact=True))
                                    detail=model.locator(".gamma-model-telemetry")
                                    expect(detail).to_have_count(1)
                                    detail.locator("summary").click()
                                    values=[call.get(k) for k in fields[:-1]]
                                    expect(detail.locator("dd")).to_have_text(["unavailable" if x is None else str(x) for x in values])
                                    detail.locator("summary").click()
                                p=entry["persistence"]
                                expected={"admission":dossier["admission"]["sha256"],"intervention":dossier["intervention"]["sha256"],
                                          "verify":dossier["verify"]["sha256"],"comparison":dossier["comparison_sha256"],"dossier":dossier["dossier_sha256"]}
                                require(p["receipt_sha256"]==expected and p["original_run_id"]==dossier["run_id"]
                                        and p["comparison_run_id"]==dossier["comparison_run_id"] and p["historical_only"] is True
                                        and all(p[k] is False for k in ("live_sql_attested","service_restart_attested","production_authorized")),"native persistence binding")
                                section=card.locator(".gamma-persistence-receipts")
                                expect(section).to_contain_text("Comparison: "+dossier["comparison_run_id"])
                                section.locator("summary").click()
                                expect(section.locator("dd")).to_have_text(list(expected.values()))
                                section.locator("summary").click()
                                expect(card).to_contain_text("Root cause: "+dossier["diagnostic"]["root_cause"])
                                expect(card).to_contain_text(dossier["intervention"]["sha256"])
                                expect(card).to_contain_text(str(len(dossier["original_evidence"]))+" original + "+str(len(dossier["comparison_evidence"]))+" comparison Evidence")
                                expect(card).to_contain_text("Worker identity not attested")
                                expect(card).to_contain_text("Learn not eligible")
                                _,context=catalog.original_context(entry["run_id"])
                                affected=context["affected"]
                                potential=entry["potential_impact"]
                                expected_depths={}
                                for n in affected:
                                    expected_depths[n["depth"]]=expected_depths.get(n["depth"],0)+1
                                require(potential["root"]==context["root"]
                                        and potential["node_count_including_root"]==len(affected)
                                        and potential["depth_counts"]==[{"depth":k,"count":v} for k,v in sorted(expected_depths.items())]
                                        and potential["impact_snapshot_sha256"]==digest(sorted(affected,key=lambda n:n["node_id"]))
                                        and potential["historical_topology_attested"] is False
                                        and potential["measured_business_impact"] is False
                                        and potential["causality_established"] is False,"Twin projection binding")
                                impact=card.locator(".gamma-comparison-impact:not(.gamma-business-exposure)")
                                expect(impact).to_contain_text(context["root"])
                                expect(impact).to_contain_text(str(len(affected))+" potential nodes including root")
                                for depth,count in sorted(expected_depths.items())[:12]:
                                    expect(impact).to_contain_text("Depth "+str(depth)+" · "+str(count))
                                expect(impact).to_contain_text("not historical topology or measured business outage")
                                from enterprise_context import digest as graph_digest
                                graph=catalog._read_graph()
                                exposure=graph.scope(context["root"])
                                business=entry["business_context"]
                                require(business["classification"]=="SYNTHETIC_ENTERPRISE_POTENTIAL_EXPOSURE"
                                        and business["root"]==context["root"]
                                        and business["historical_topology_attested"] is False
                                        and business["observed_outage_established"] is False
                                        and business["causality_established"] is False
                                        and business["production_authorized"] is False
                                        and business["operational_decision"]=="DENY"
                                        and business["topology_sha256"]==graph_digest({"nodes":sorted(graph.nodes.values(),key=lambda n:n["node_id"]),"edges":sorted(graph.edges)})
                                        and business["groups"]=={k:[{f:graph.nodes[n][f] for f in ("node_id","type","name","site")} for n in sorted(ids)] for k,ids in exposure.items()},
                                        "business exposure graph binding")
                                section=card.locator(".gamma-business-exposure")
                                expect(section).to_have_count(1)
                                expect(section).to_contain_text("no observed outage")
                                labels={"applications":"Applications","groups":"Business groups","users":"Users","sites":"Sites","technical":"Technical resources","assets":"Assets","infrastructure":"Infrastructure","application_hosts":"Application hosts"}
                                tiles=section.locator(".overview-kpis > div")
                                expect(tiles).to_have_count(8)
                                for k,label in labels.items():
                                    tile=tiles.filter(has=page.get_by_text(label,exact=True))
                                    expect(tile).to_have_count(1)
                                    expect(tile.locator("p")).to_have_text(str(len(exposure[k])))
                                section.locator("summary").click()
                                for k,entries in business["groups"].items():
                                    for n in entries:
                                        expect(section.get_by_text(n["name"]+" · "+n["type"]+" · "+n["site"]+" · "+n["node_id"],exact=True).first).to_be_visible()
                                section.locator("summary").click()
                            ops=panel.locator(".gamma-ai-operations")
                            expect(ops).to_contain_text("Validated receipts: "+str(2*len(cases))+" / "+str(2*len(cases))+" expected")
                            for role,calls in source_calls.items():
                                tile=ops.locator(".overview-kpis > div").filter(has_text=role)
                                expect(tile).to_contain_text("Median latency: "+format(median(c["latency_ms"] for c in calls)/1000,".3f")+" s")
                                for field,label in (("total_tokens","Total tokens"),("prompt_tokens","Prompt tokens"),("completion_tokens","Completion tokens"),("request_count","Requests"),("retry_count","Retries"),("request_bytes","Request bytes")):
                                    known=[c[field] for c in calls if c.get(field) is not None]
                                    expect(tile).to_contain_text(label+": "+(str(sum(known)) if known else "unavailable")+" ("+str(len(known))+"/"+str(len(calls))+" reported)")
                            persistence=panel.locator(".gamma-data-persistence")
                            expect(persistence).to_contain_text("Guarded dossiers: "+str(len(cases))+" / "+str(len(cases))+" selected")
                            expect(persistence.locator(".overview-kpis > div").filter(has_text="Receipt fingerprints").locator("p")).to_have_text(str(5*len(cases)))
                            focus=page.locator("#overview-comparison-focus")
                            workspace=page.locator("#overview-comparison-panel")
                            focus.click()
                            expect(focus).to_have_attribute("aria-pressed","true")
                            bounds=workspace.bounding_box()
                            require(bounds is not None and all(abs(bounds[key]-expected)<=2
                                    for key,expected in (("x",0),("y",0),("width",width),("height",height))),
                                    "focused comparison desktop bounds")
                            expect(panel.locator("tbody tr")).to_have_count(len(cases))
                            expect(cards).to_have_count(len(cases))
                            media_dir=output/"comparative"
                            media_dir.mkdir(exist_ok=False)
                            workspace.evaluate("(el) => {el.scrollTop=0;}")
                            comparison_capture=media_dir/"gamma-persisted-comparison-1920x1080.png"
                            page.screenshot(path=str(comparison_capture),animations="disabled")
                            cards.first.evaluate("(el) => el.scrollIntoView({block:'start'})")
                            diagnostic_capture=media_dir/"gamma-persisted-diagnostics-1920x1080.png"
                            page.screenshot(path=str(diagnostic_capture),animations="disabled")
                            comparative_media=[{"file":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for p in (comparison_capture,diagnostic_capture)]
                            (media_dir/"receipt.json").write_text(json.dumps({
                                "classification":"PERSISTED_HISTORICAL_GAMMA_COMPARISON",
                                "source_sha":sha,"run_ids":comparison_runs,"viewport":[width,height],
                                "captures":comparative_media,
                                "dossier_sha256":[row["dossier_sha256"] for row in summary["rows"]],
                                "no_response_fixtures":True,"production_authorized":False,
                                "live_runtime_bound":False,"operational_decision":"DENY"
                            },sort_keys=True,indent=2)+"\n")
                            focus.press("Escape")
                            expect(focus).to_have_attribute("aria-pressed","false")
                            expect(cards).to_have_count(len(cases))
                            selector.select_option([])
                            expect(panel).to_be_hidden()
                            expect(panel).to_be_empty()
                        require(not errors,"browser script errors")
                        posts=[(url,json.loads(data)) for method,url,data in requests if method=="POST"]
                        require(posts==[(base+"/api/v1/enterprise-proxy/history",{"run_id":c["run_id"]}) for c in cases]
                                + ([(base+"/api/v1/enterprise-proxy/comparison",{"run_ids":comparison_runs})] if comparison_runs else []),
                                "unexpected browser mutation or request")
                        memory_gets=[url for method,url,_ in requests if method=="GET" and "/api/v1/resolution-memory?" in url]
                        require(memory_gets==[base+"/api/v1/resolution-memory?run_id="+c["run_id"] for c in cases],"unexpected Learn reads")
                        require(all(urlsplit(url).netloc==urlsplit(base).netloc for _,url,_ in requests if url.startswith(("http:","https:"))),"external browser request")
                        page.close()
                finally:browser.close()
        finally:http.shutdown();thread.join(5)
    require(len(records)==len(cases)*len(views) and len(list(output.glob("*.png")))==len(cases)*len(views)*3,"capture inventory")
    require(hashes(root,cases)==before and read_catalog(cp,token)==inventory,"historical browser changed persisted data")
    receipt={"classification":"SOURCE_ENTERPRISE_PROXY_GAMMA_POST_RESTART_BROWSER","source_sha":sha,"result":"PASS",
             "campaign_profile":profile,"cases":records,"runs":counts["runs"],"evidence":counts["evidence"],"desktop_viewports":len(views),"captures":len(records)*3,
             "learn_positive_reads":sum(r["learn_case_sha256"] is not None for r in records),
             "learn_negative_reads":sum(r["learn_case_sha256"] is None for r in records),
             "database_sha256":before,"no_response_fixtures":True,"production_authorized":False,
             "new_inferences_by_browser":0,"new_submissions_by_browser":0,"new_actions_by_browser":0}
    require(len(comparative_media)==2,"comparative media inventory")
    receipt["comparative_media_directory"]="comparative"
    receipt["comparative_media"]=comparative_media
    (output/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    print(json.dumps({k:v for k,v in receipt.items() if k not in ("cases","database_sha256")},sort_keys=True))


if __name__=="__main__":
    require(len(sys.argv)==4,"campaign report, restart receipt and output directory required")
    with local_relays(False):
        qualify(*(Path(x) for x in sys.argv[1:]))
