"""Desktop Chromium over real persisted Datacenter Runs; read-only LAB."""
import hashlib,json,os,re,subprocess,sys,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from http_demo import server
from playwright.sync_api import sync_playwright,expect
from enterprise_datacenter_scenarios import BY_ID

def port(service,n):
    value=subprocess.check_output(["docker","compose","-f","v3-spike/kit/compose.poc-source.yml","port",service,str(n)],text=True).strip()
    if not re.fullmatch(r"127\.0\.0\.1:[0-9]{4,5}",value):
        raise ValueError("non-loopback binding")
    return int(value.rsplit(":",1)[1])

def run(report,out,dns=None):
    if (os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted"
        or os.environ.get("V3_ROOT")!="/tmp/aiops-v3-ci"):
        raise ValueError("disposable CI required")
    sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    if (report["source_sha"]!=sha or report["result"]!="PASS" or report["distinct_runs"]!=len(BY_ID)
        or report["distinct_evidence"]!=4*len(BY_ID) or report["worker_executions"]!=0
        or report["production_authorized"] is not False):
        raise ValueError("foreign persistence report")
    rows=report["scenarios"]
    if (len(rows)!=len(BY_ID) or {x["scenario_id"] for x in rows}!=set(BY_ID)
        or len({x["run_id"] for x in rows})!=len(BY_ID)):
        raise ValueError("incomplete scenario roster")
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    cp,tp,ep=port("core",810),port("twin",811),port("evidence",812)
    token=os.environ["V3_LAB_TOKEN"]
    captures=[];cases=[];writes=[];responses=[];dns_cases=[]
    with server(core_config=(cp,token,"unused"),context_config=(tp,ep,"NODE-CI-ROOT","INC-CI-CONTEXT")) as gamma:
        thread=threading.Thread(target=gamma.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True)
                try:
                    page=browser.new_page(viewport={"width":1600,"height":1000},device_scale_factor=1)
                    page.on("request",lambda req:writes.append(req.method+" "+req.url) if req.method not in ("GET","HEAD") else None)
                    page.on("response",lambda resp:responses.append((resp.url,resp.status)))
                    def capture(name,locator=None):
                        dest=out/(name+".png")
                        if locator is None:page.screenshot(path=str(dest),animations="disabled")
                        else:locator.screenshot(path=str(dest),animations="disabled")
                        raw=dest.read_bytes()
                        if not raw.startswith(b"\x89PNG\r\n\x1a\n"):raise ValueError("invalid capture")
                        captures.append({"file":dest.name,"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)})
                    page.goto("http://127.0.0.1:%d/"%gamma.server_port)
                    page.locator("#overview-persisted-refresh").click()
                    expect(page.locator("#overview-persisted-status")).to_contain_text("persisted DEMO runs / DENY",timeout=15000)
                    for saved in rows:
                        ident=saved["scenario_id"];rid=saved["run_id"];iid=saved["incident_id"]
                        assert re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
                        expect(page.locator("#overview-persisted option[value='"+rid+"']")).to_have_count(1)
                    page.locator("#operator-overview").scroll_into_view_if_needed()
                    capture("00-persisted-catalogue")
                    library=page.locator("#gx-cmdb-history")
                    library.locator(":scope > summary").click()
                    def upload(data):
                        library.locator("input").set_input_files({"name":"readback.json","mimeType":"application/json",
                            "buffer":json.dumps(data).encode()})
                    duplicate=json.loads(json.dumps(report))
                    duplicate["scenarios"][0]["evidence"][0]=rows[1]["evidence"][0]
                    upload(duplicate)
                    expect(library).to_contain_text("Campagne incompatible")
                    expect(library.locator("option")).to_have_count(0)
                    mismatch=json.loads(json.dumps(report))
                    mismatch["scenarios"][0]["modeled_incident"]+=1
                    upload(mismatch)
                    expect(library.locator("option")).to_have_count(len(rows))
                    library.get_by_text("Ouvrir le dossier enregistré",exact=True).click()
                    expect(page.locator("#gx-cmdb-match")).to_contain_text("Archive discordante",timeout=15000)
                    upload(report)
                    expect(library.locator("option")).to_have_count(len(rows))
                    expect(page.locator("#gx-cmdb-match")).to_have_count(0)
                    for i,saved in enumerate(rows,1):
                        ident=saved["scenario_id"];rid=saved["run_id"];iid=saved["incident_id"]
                        prefix=f"{i:02d}-{ident.lower()}"
                        if i==1:
                            library.locator("select").select_option(rid)
                            library.get_by_text("Ouvrir le dossier enregistré",exact=True).click()
                        else:
                            page.locator("#overview-persisted").select_option(rid)
                            page.locator("#overview-persisted-open").click()
                        expect(page.locator("#overview-status")).to_have_text("Contexte du dossier vérifié · DENY",timeout=15000)
                        expect(page.locator("#overview-identity")).to_contain_text(rid)
                        expect(page.locator("#overview-identity")).to_contain_text(iid)
                        expect(page.locator("#overview-evidence-count")).to_have_text("4")
                        expect(page.locator("#overview-context-summary")).to_contain_text("Cause racine inconnue (UNKNOWN)")
                        expect(page.locator("#overview-modeled-scenario")).to_be_visible(timeout=15000)
                        expect(page.locator("#overview-modeled-title")).to_contain_text(ident)
                        expect(page.locator("#gx-cmdb-match")).to_contain_text("4 preuves vérifiées")
                        observed=set()
                        for phase in ("baseline","incident","log","event"):
                            button=page.locator("#gx-cmdb-phases [data-phase='"+phase+"']")
                            button.click()
                            expect(button).to_have_attribute("aria-pressed","true")
                            text=page.locator("#gx-cmdb-proof").inner_text()
                            assert saved["asset_id"] in text and "Rétablissement non mesuré" in text
                            observed.update(e["evidence_id"] for e in saved["evidence"]
                                            if e["evidence_id"] in text and e["payload_hash"] in text)
                        assert observed=={e["evidence_id"] for e in saved["evidence"]}
                        expect(page.locator("#overview-modeled-hash")).to_have_text(saved["binding_sha256"])
                        expect(page.locator("#overview-modeled-safety")).to_contain_text("Aucune panne attestée")
                        expect(page.locator("#overview-modeled-safety")).to_contain_text("Aucune autorisation · DENY")
                        expect(page.locator("#overview-modeled-values")).to_contain_text("Baseline: "+str(saved["modeled_baseline"])+" "+saved["unit"])
                        expect(page.locator("#overview-modeled-values")).to_contain_text("Incident: "+str(saved["modeled_incident"])+" "+saved["unit"])
                        expect(page.locator("#overview-modeled-values .gamma-depth-bar")).to_have_count(2)
                        expect(page.locator("#e17-op-submit")).to_be_disabled()
                        page.locator("#overview-modeled-scenario").scroll_into_view_if_needed()
                        capture(prefix+"-overview")
                        page.locator("#overview-timeline-open").click()
                        expect(page.locator("#enterprise-result")).to_contain_text(saved["binding_sha256"],timeout=15000)
                        expect(page.locator("#enterprise-result")).to_contain_text(ident)
                        expect(page.locator("#enterprise-result")).to_contain_text("Modeled scenario readback — not measured incidents")
                        expect(page.locator("#enterprise-result")).to_contain_text("COMPLETE_MODELED_WINDOW")
                        expect(page.locator("#timeline-state")).to_have_text("4 scoped signals · "+rid+" · DENY")
                        expect(page.locator("#timeline-signals li")).to_have_count(4)
                        timeline=page.locator("#timeline-signals").inner_text()
                        assert timeline.count("Modeled — not measured")==4 and '"classification":"MODEL_GENERATED"' not in timeline
                        for e in saved["evidence"]:
                            if e["evidence_id"] not in timeline or e["payload_hash"] not in timeline:
                                raise ValueError("browser Evidence binding mismatch")
                        capture(prefix+"-timeline",page.locator("#enterprise-timeline"))
                        cases.append({"scenario_id":ident,"run_id":rid,"incident_id":iid,
                                      "binding_sha256":saved["binding_sha256"],
                                      "evidence_ids":sorted(e["evidence_id"] for e in saved["evidence"]),
                                      "overview":captures[-2]["file"],"timeline":captures[-1]["file"]})
                    page.locator("#inventory-load").click()
                    expect(page.locator("#inventory-result")).to_contain_text("64 nodes · 115 typed relationships",timeout=15000)
                    for saved in rows:
                        root=saved["asset_id"]
                        page.locator("#inventory-root").select_option(root)
                        expect(page.locator("#inventory-graph-state")).to_contain_text(root)
                        expect(page.locator("#inventory-graph-state")).to_contain_text("topology only / DENY")
                    page.locator("#inventory-graph").scroll_into_view_if_needed()
                    capture("28-twin-inventory")
                    if dns is not None:
                        assert dns["source_sha"]==sha and dns["result"]=="PASS" and dns["rejected_pairs"]==6
                        for index,d in enumerate(dns["comparisons"],1):
                            rid,cid=d["original_run_id"],d["comparison_run_id"]
                            page.locator("#overview-persisted").select_option(rid)
                            page.locator("#overview-persisted-open").click()
                            expect(page.locator("#overview-status")).to_have_text("Contexte du dossier vérifié · DENY",timeout=15000)
                            page.locator("#overview-verify-open").click()
                            expect(page.locator("#e17-original")).to_have_value(rid)
                            page.locator("#e17-catalog-read").click()
                            expect(page.locator("#e17-catalog-choice")).to_be_enabled(timeout=15000)
                            page.locator("#e17-catalog-choice").select_option(cid)
                            page.locator("#dns-verify-read").click()
                            expect(page.locator("#dns-verify-result")).to_be_visible(timeout=15000)
                            expect(page.locator("#dns-verify-state")).to_have_text(d["state"]+" — measured DNS component / DENY")
                            expect(page.locator("#dns-verify-proof")).to_contain_text(d["comparison_sha256"])
                            expect(page.locator("#dns-verify-bars")).to_contain_text("incident: 100% failures")
                            expect(page.locator("#dns-verify-bars")).to_contain_text("recovery: "+str(int(d["windows"]["recovery"]["failure_rate_pct"]))+"% failures")
                            capture("dns-"+str(index)+"-"+d["state"].lower(),page.locator("#dns-verify-result"))
                            dns_cases.append({"original_run_id":rid,"comparison_run_id":cid,"state":d["state"],"comparison_sha256":d["comparison_sha256"],"capture":captures[-1]["file"]})
                            other=dns["comparisons"][1-(index-1)]["comparison_run_id"]
                            page.locator("#e17-catalog-choice").select_option(other)
                            expect(page.locator("#dns-verify-result")).to_be_hidden()
                            page.locator("#dns-verify-read").click()
                            expect(page.locator("#e17-state")).to_have_text("UNKNOWN / DENY — DNS comparison not verified",timeout=15000)
                            expect(page.locator("#dns-verify-result")).to_be_hidden()
                    if writes:raise ValueError("unexpected mutating browser request")
                    for row in cases:
                        if not any(url.endswith("/api/v1/enterprise-context?run_id="+row["run_id"]) and status==200 for url,status in responses):
                            raise ValueError("missing real context response")
                finally:browser.close()
        finally:gamma.shutdown();thread.join(5)
    result={"classification":"V3_DATACENTER_GAMMA_DESKTOP_READBACK","source_sha":sha,"result":"PASS",
            "viewport":[1600,1000],"cases":cases,"captures":captures,"mutating_requests":len(writes),
            "real_ai":"NOT_RUN","worker_executions":0,"production_authorized":False,"operational_decision":"DENY"}
    # This disposable CI job collects *.json alongside the desktop capture directory.
    # Send the blind file alone to evaluators. Never include the manifest or scoring key.
    from gamma_rag_score import cmdb_cases, cmdb_export, cmdb_report
    probes=cmdb_cases(report)
    wire=cmdb_export(probes)
    serialized=json.dumps(wire,ensure_ascii=False,sort_keys=True)
    if (len(probes)!=2*len(rows) or sum(len(c["signals"]) for c in wire["cases"].values())!=4*len(rows)
            or any(row[key] in serialized for row in rows for key in ("scenario_id","run_id","incident_id"))):
        raise ValueError("unblinded or incomplete CMDB replay")
    with (out.parent/"cmdb-blind.json").open("x",encoding="utf-8") as handle:
        handle.write(serialized+"\n")
    result["cmdb_replay"]=cmdb_report(probes,{})
    if dns is not None:result["dns_cases"]=dns_cases
    (out/"manifest.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    return result

if __name__=="__main__":
    if len(sys.argv) not in (3,4):raise SystemExit("usage: browser.py READBACK_JSON NEW_CAPTURE_DIR [DNS_READBACK_JSON]")
    dns=json.loads(Path(sys.argv[3]).read_text()) if len(sys.argv)==4 else None
    print(json.dumps(run(json.loads(Path(sys.argv[1]).read_text()),Path(sys.argv[2]),dns),sort_keys=True))
