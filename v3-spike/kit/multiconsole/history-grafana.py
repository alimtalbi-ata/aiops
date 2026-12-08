"""Provision and verify native historical Grafana views from the qualified TSDB export."""
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

PHASES=("baseline","incident","after")
DS={"type":"prometheus","uid":"v3-measured-history"}

def require(ok,msg):
    if not ok: raise ValueError(msg)

def load(root):
    r=json.loads((root/"receipt.json").read_text())
    n=json.loads((root/"native-receipt.json").read_text())
    if r.get("classification")=="V3_E32_HISTORICAL_AGGREGATE_TSDB_EXPORT_ONLY":
        profiles={
            "qa/v3-convergence-e32-receipt-20261207":("559d6863cefb941b1b184ed08600509214844cbf",
                "83ff7e474130dbfbe990240577be3a7a901c2933f2d2b428593e049bc21d027a","RUN-2EE074F2FDE95DAB"),
            "archive/v3-e32-central-negative-observability-20261208":("107287a5e85be0cc2aaf7cee838cf4a03210333e",
                "sha256:470436d25d0ae351f9f8c5c845b956b2f0854e56d84f03f28a3e8fb6c01fc536","RUN-DA1D95B8378918DE")}
        ref=os.environ["GITHUB_REF_NAME"]
        if ref=="archive/v3-e32-negative-grafana-rich-20261208":
            ref="archive/v3-e32-central-negative-observability-20261208"
        profile=profiles.get(ref)
        require(profile is not None
                and r["source_sha"]==profile[0]
                and r["archive_sha256"]==profile[1]
                and r["timestamp_semantics"]=="ARCHIVE_PUBLICATION_NOT_PROBE_OBSERVATION"
                and r["probe_samples"] is None and r["metric_samples"]==3
                and n["result"]=="PASS" and n["source_sha"]==os.environ["GITHUB_SHA"]
                and n["native_samples"]==3 and n["historical_source_sha"]==r["source_sha"]
                and n["archive_sha256"]==r["archive_sha256"]
                and n["openmetrics_sha256"]==r["openmetrics_sha256"]==hashlib.sha256((root/"historical-probes.om").read_bytes()).hexdigest()
                and all(x["historical_only"] is True and x["live_runtime_bound"] is False and x["production_authorized"] is False for x in (r,n)),
                "qualified E32 aggregate required")
        rid=profile[2]
        if rid=="RUN-DA1D95B8378918DE":
            require(r["recorded_core_status"]=="BLOCKED" and r["recorded_core_version"]==4
                    and r["temporal_run_id"]=="01a25629-0442-72f8-b3b2-67780835bf6e"
                    and r["receiver_run"]==48086376530 and r["original_artifact_id"]==16178558750
                    and r["archive_publication_at"]=="2026-12-08T14:57:55Z","native terminal identity")
        verdict="NOT_RECOVERED" if rid=="RUN-DA1D95B8378918DE" else "RECOVERED"
        rows=r["rows"]
        require(len(rows)==3 and {x["phase"]:x["success"] for x in rows}=={"baseline":5,"incident":0,"after":0 if verdict=="NOT_RECOVERED" else 5}
                and all(x["run_id"]==rid and x["sample"]=="aggregate" and x["incident_type"]=="CACHE_CONNECTION_FAILURE"
                        and x["verdict"]==verdict and x["observed_at_ms"]==r["first_observed_at_ms"]==r["last_observed_at_ms"] for x in rows),
                "E32 aggregate inventory")
        return r,{("CACHE_CONNECTION_FAILURE",verdict,rid):rows}
    require(n["result"]=="PASS" and n["source_sha"]==os.environ["GITHUB_SHA"]
            and n["native_samples"]==r["metric_samples"]==180 and r["probe_samples"]==90
            and n["historical_source_sha"]==r["source_sha"]
            and n["archive_sha256"]==r["archive_sha256"]
            and n["openmetrics_sha256"]==hashlib.sha256((root/"historical-probes.om").read_bytes()).hexdigest()
            and n["historical_only"] is True and n["live_runtime_bound"] is False
            and n["production_authorized"] is False,"qualified native historical data required")
    groups={}
    for row in r["rows"]:
        require(re.fullmatch(r"RUN-[A-F0-9]{16}",row["run_id"]) and row["phase"] in PHASES
                and row["incident_type"] in ("VCENTER_API_DOWN","NAS_PROTOCOL_UNAVAILABLE","NETWORK_PACKET_LOSS")
                and row["verdict"] in ("RECOVERED","NOT_RECOVERED"),"row scope")
        groups.setdefault((row["incident_type"],row["verdict"],row["run_id"]),[]).append(row)
    require(len(groups)==6 and sum(map(len,groups.values()))==90,"six cases")
    return r,groups

def definitions(root):
    r,groups=load(root)
    dashboards=[]; checks=[]
    if r.get("classification")=="V3_E32_HISTORICAL_AGGREGATE_TSDB_EXPORT_ONLY":
        (_,verdict,rid),rows=next(iter(groups.items()))
        targets=[]
        for phase in PHASES:
            row=next(x for x in rows if x["phase"]==phase)
            sec,rem=divmod(row["observed_at_ms"],1000)
            selector='aiops_e32_historical_batch_probe_successes{scope="historical_lab",run_id="'+rid+'",phase="'+phase+'",source_sha="'+r["source_sha"]+'"} @ '+f"{sec}.{rem:03d}"
            targets.append({"refId":chr(65+len(targets)),"expr":selector,"legendFormat":phase.upper(),"instant":True,"range":False,"datasource":DS})
            checks.append({"run_id":rid,"phase":phase,"mode":"aggregate","selector":selector,"expr":selector,"expected":row["success"],"samples":{"aggregate":row["success"]}})
        panel={"id":1,"title":"CACHE_CONNECTION_FAILURE / "+verdict,"description":"Recorded aggregate successful probes / 5. Time is archive publication, NOT probe observation. "+rid,
               "type":"stat","datasource":DS,"gridPos":{"x":0,"y":0,"w":24,"h":10},"targets":targets,
               "fieldConfig":{"defaults":{"unit":"none","decimals":0,"min":0,"max":5,"thresholds":{"mode":"absolute","steps":[{"color":"red","value":None},{"color":"green","value":5}]}},"overrides":[]},
               "options":{"reduceOptions":{"values":False,"calcs":["lastNotNull"],"fields":""},"orientation":"horizontal","textMode":"value_and_name","colorMode":"value","graphMode":"none","justifyMode":"auto"}}
        explanation={"id":2,"title":"Provenance and scope — no live health","type":"text","gridPos":{"x":0,"y":10,"w":24,"h":9},
                     "options":{"mode":"markdown","content":"## Historical Cache recovery | "+rid+"\nRecorded probe success counts: **"+" / ".join(str(next(x["success"] for x in rows if x["phase"]==phase)) for phase in PHASES)+"** (five probes per phase).\n\nArchive publication: "+r["archive_publication_at"]+" — not the incident or measurement time. Individual timings and model latencies were not exported.\n\nOriginal Evidence: O001–O003. Root cause UNKNOWN. Learn not eligible. Operational decision DENY.\n\nSource: "+r["source_sha"]+"\n\nArchive SHA-256: "+r["archive_sha256"]}}
        if "recorded_core_status" in r:
            explanation["options"]["content"]+="\n\nRecorded Core closure: **"+r["recorded_core_status"]+" v"+str(r["recorded_core_version"])+"**. Temporal execution: "+r["temporal_run_id"]+". Historical archive, no live correlation."
        panels=[panel,explanation]
        if os.environ["GITHUB_REF_NAME"]=="archive/v3-e32-negative-grafana-rich-20261208":
            # Same three measured aggregate samples; failures are derived, not additional observations.
            panel["title"]="Successful probes / 5"
            panel["gridPos"]={"x":0,"y":0,"w":12,"h":6}
            failed=json.loads(json.dumps(panel))
            failed.update(id=3,title="Failed probes / 5",description="Derived as five minus the recorded success count. Historical aggregate, not additional probes.",gridPos={"x":12,"y":0,"w":12,"h":6})
            failed["fieldConfig"]["defaults"]["thresholds"]={"mode":"absolute","steps":[{"color":"green","value":None},{"color":"red","value":1}]}
            for target,check in zip(failed["targets"],list(checks)):
                target["expr"]="5 - ("+check["selector"]+")"
                checks.append({**check,"mode":"derived_failures","expr":target["expr"],"expected":5-check["expected"]})
            explanation["gridPos"]={"x":0,"y":6,"w":15,"h":10}
            explanation["options"]["content"]="**Historical LAB — not live**\\n\\nRun: "+rid+"\\n\\nSource: "+r["source_sha"]+"\\n\\nArchive SHA-256: "+r["archive_sha256"]+"\\n\\nPublication: "+r["archive_publication_at"]+" (not probe time). Three aggregate measurements; individual timings unavailable. Original Evidence O001–O003."
            outcome={"id":4,"title":"Recorded Core and Temporal outcome","type":"text","gridPos":{"x":15,"y":6,"w":9,"h":10},
                     "options":{"mode":"markdown","content":"## "+r["recorded_core_status"]+" v"+str(r["recorded_core_version"])+"\\n\\nVerify: **"+verdict+"**\\n\\nTemporal: "+r["temporal_run_id"]+"\\n\\nRoot cause: UNKNOWN\\n\\nLearn: not eligible · production: DENY\\n\\nHistorical receipts only; no live workflow."}}
            panels=[panel,failed,explanation,outcome]
        dashboards.append({"uid":"v3-e32-history","title":"AIOPS V3 | E32 HISTORICAL LAB — Cache recovery","schemaVersion":39,"version":1,"editable":False,"refresh":"",
                           "tags":["historical-lab","not-live"],"timezone":"utc","time":{"from":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(r["first_observed_at_ms"]/1000-1)),
                           "to":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(r["last_observed_at_ms"]/1000+2))},"panels":panels})
        return r,dashboards,checks
    for mode in ("success","duration"):
        panels=[]
        for i,((kind,verdict,rid),rows) in enumerate(sorted(groups.items()),1):
            targets=[]
            for phase in PHASES:
                batch=[x for x in rows if x["phase"]==phase]
                require(len(batch)==5 and len({x["observed_at_ms"] for x in batch})==1,"batch scope")
                ms=batch[0]["observed_at_ms"]; sec,rem=divmod(ms,1000)
                metric="aiops_history_probe_success" if mode=="success" else "aiops_history_probe_duration_seconds"
                selector=metric+'{scope="historical_lab",run_id="'+rid+'",phase="'+phase+'",source_sha="'+r["source_sha"]+'"} @ '+f"{sec}.{rem:03d}"
                # Separate phase selectors prevent the lookback window from mixing batches.
                expr=("sum(" if mode=="success" else "avg(")+selector+")"
                expected=sum(x["success"] for x in batch) if mode=="success" else sum(x["elapsed_ns"] for x in batch)/5e9
                targets.append({"refId":chr(65+len(targets)),"expr":expr,"legendFormat":phase.upper(),"instant":True,"range":False,"datasource":DS})
                checks.append({"run_id":rid,"phase":phase,"mode":mode,"selector":selector,"expr":expr,"expected":expected,
                               "samples":{str(x["sample"]):x["success"] if mode=="success" else x["elapsed_ns"]/1e9 for x in batch}})
            defaults={"unit":"none" if mode=="success" else "s","decimals":0 if mode=="success" else 4,"min":0}
            if mode=="success":
                defaults.update(max=5,thresholds={"mode":"absolute","steps":[{"color":"red","value":None},{"color":"green","value":5}]} )
            else: defaults["color"]={"mode":"fixed","fixedColor":"blue"}
            panels.append({"id":i,"title":kind+" / "+verdict,"description":"Historical LAB — "+rid+"; recorded batch timestamps, not live scrapes.",
                           "type":"stat","datasource":DS,"gridPos":{"x":((i-1)%2)*12,"y":((i-1)//2)*6,"w":12,"h":6},
                           "targets":targets,"fieldConfig":{"defaults":defaults,"overrides":[]},
                           "options":{"reduceOptions":{"values":False,"calcs":["lastNotNull"],"fields":""},"orientation":"horizontal",
                                      "textMode":"value_and_name","colorMode":"value","graphMode":"none","justifyMode":"auto"}})
        dashboards.append({"uid":"v3-history-"+mode,"title":"AIOPS V3 | HISTORICAL LAB — "+("Successful probes / 5" if mode=="success" else "Mean probe duration (s)"),
                           "schemaVersion":39,"version":1,"editable":False,"refresh":"","tags":["historical-lab","not-live"],
                           "timezone":"utc","time":{"from":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(r["first_observed_at_ms"]/1000-1)),
                                                      "to":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(r["last_observed_at_ms"]/1000+2))},
                           "panels":panels})
    return r,dashboards,checks

def prepare(root,config):
    r,dashboards,checks=definitions(root)
    config.mkdir(exist_ok=False)
    for d in dashboards:
        (config/(d["uid"]+".json")).write_text(json.dumps(d,sort_keys=True,indent=2)+"\n")
    (config/"datasource.yml").write_text("apiVersion: 1\ndatasources:\n  - name: Historical LAB only\n    uid: v3-measured-history\n    type: prometheus\n    access: proxy\n    url: http://history-prometheus:9090\n    editable: false\n    isDefault: true\n")
    (config/"provider.yml").write_text("apiVersion: 1\nproviders:\n  - name: Historical LAB\n    type: file\n    disableDeletion: true\n    editable: false\n    options:\n      path: /etc/aiops-history\n")
    (config/"prometheus.yml").write_text("global:\n  scrape_interval: 60s\nscrape_configs: []\n")
    for p in config.iterdir(): p.chmod(0o644)
    config.chmod(0o755)
    (root/"grafana-query-contract.json").write_text(json.dumps(checks,sort_keys=True,indent=2)+"\n")

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def verify(root,origin,prom_origin=None):
    from playwright.sync_api import sync_playwright,expect
    r,dashboards,checks=definitions(root)
    u=urlsplit(origin)
    require(origin==f"http://127.0.0.1:{u.port}" and u.port not in (None,7770,7777,7790),"loopback")
    password=os.environ["HISTORY_GRAFANA_PASSWORD"]
    auth="Basic "+base64.b64encode(("admin:"+password).encode()).decode()
    opener=build_opener(ProxyHandler({}),NoRedirect())
    def get(path):
        with opener.open(Request(origin+path,headers={"Authorization":auth}),timeout=10) as response:
            raw=response.read(4194305)
            require(response.status==200 and len(raw)<=4194304,"Grafana response")
            return json.loads(raw)
    prefix="/api/datasources/proxy/uid/v3-measured-history/api/v1/query?"
    # A provisioned datasource and dashboard do not yet prove the proxy route
    # or TSDB is available. Qualify one identical real query at both boundaries.
    # Bounded retries apply only to startup HTTP/transport failures.
    startup={"classification":"V3_HISTORY_DATASOURCE_STARTUP","source_sha":os.environ["GITHUB_SHA"],
             "production_authorized":False,"direct":[],"proxy":[],"result":"INCOMPLETE"}
    def save_startup():
        (root/"datasource-startup.json").write_text(json.dumps(startup,sort_keys=True,indent=2)+"\n")
    save_startup()
    first=checks[0]
    def verify_first(result):
        require(result["status"]=="success" and result["data"]["resultType"]=="vector","startup PromQL")
        rows=result["data"]["result"]
        require(len(rows)==len(first["samples"]) and {s["metric"]["sample"] for s in rows}==set(first["samples"]),"startup sample inventory")
        require(all(math.isclose(float(s["value"][1]),first["samples"][s["metric"]["sample"]],rel_tol=0,abs_tol=1e-12) for s in rows),"startup sample value")
    def transient_read(name,read):
        for attempt in range(20):
            item={"attempt":attempt+1}
            try:
                result=read()
                item["http"]=200
                verify_first(result)
                item["result"]="PASS"
                return
            except HTTPError as exc:
                item.update(http=exc.code,result="HTTP_ERROR")
                # No body, token, endpoint or arbitrary exception message exported.
                if exc.code not in (404,502,503,504) or attempt==19:
                    raise
            except (URLError,TimeoutError,ConnectionError) as exc:
                item.update(result="TRANSPORT_ERROR",error_type=type(exc).__name__)
                if attempt==19: raise
            except Exception as exc:
                item.update(result="FAIL",error_type=type(exc).__name__)
                raise
            finally:
                startup[name].append(item)
                save_startup()
            time.sleep(2)
    if prom_origin is not None:
        direct=urlsplit(prom_origin)
        require(prom_origin==f"http://127.0.0.1:{direct.port}" and direct.port not in (None,7770,7777,7790)
                and direct.port!=u.port,"separate loopback TSDB")
        def direct_read():
            with opener.open(prom_origin+"/api/v1/query?"+urlencode({"query":first["selector"]}),timeout=10) as response:
                raw=response.read(4194305)
                require(response.status==200 and len(raw)<=4194304,"direct Prometheus response")
                return json.loads(raw)
        transient_read("direct",direct_read)
    for i in range(60):
        try:
            ds=get("/api/datasources/uid/v3-measured-history")
            require(ds["url"]=="http://history-prometheus:9090" and ds["type"]=="prometheus","datasource")
            for d in dashboards:
                actual=get("/api/dashboards/uid/"+d["uid"])["dashboard"]
                require([(p["title"],[t["expr"] for t in p.get("targets",[])]) for p in actual["panels"]]==
                        [(p["title"],[t["expr"] for t in p.get("targets",[])]) for p in d["panels"]],"panel contract")
            break
        except (OSError,ValueError,KeyError):
            if i==59: raise
            time.sleep(2)
    transient_read("proxy",lambda:get(prefix+urlencode({"query":first["selector"]})))
    startup["result"]="PASS"
    save_startup()
    def query(expr):
        result=get(prefix+urlencode({"query":expr}))
        require(result["status"]=="success" and result["data"]["resultType"]=="vector","PromQL")
        return result["data"]["result"]
    for c in checks:
        samples=query(c["selector"])
        require(len(samples)==len(c["samples"]) and {s["metric"]["sample"] for s in samples}==set(c["samples"]),"sample inventory")
        require(all(math.isclose(float(s["value"][1]),c["samples"][s["metric"]["sample"]],rel_tol=0,abs_tol=1e-12) for s in samples),"raw sample")
        values=query(c["expr"])
        require(len(values)==1 and math.isclose(float(values[0]["value"][1]),c["expected"],rel_tol=0,abs_tol=1e-12),"panel value")
    receipt={"classification":"V3_NATIVE_GRAFANA_MEASURED_HISTORY","source_sha":os.environ["GITHUB_SHA"],
             "historical_source_sha":r["source_sha"],"archive_sha256":r["archive_sha256"],
             "query_count":len(checks)*2,"raw_samples_verified":r["metric_samples"],"panels":sum(len(d["panels"]) for d in dashboards),"timestamp_semantics":r.get("timestamp_semantics"),"result":"API_PASS",
             "run_ids":sorted({c["run_id"] for c in checks}),
             **{k:r[k] for k in ("campaign_report_sha256","campaign_binding_sha256","same_recorded_runs_across_gamma_glpi_mattermost_temporal","campaign_workflow_run","campaign_artifact_id") if k in r},
             "historical_only":True,"live_runtime_bound":False,"production_authorized":False,"browser_qualified":False}
    p=root/"grafana-history-receipt.json"
    p.write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    captures={}
    browser_diagnostics={}
    absolute_window={"from":r["first_observed_at_ms"]-1000,"to":r["last_observed_at_ms"]+2000}
    def preserve():
        (root/"grafana-browser-diagnostics.json").write_text(json.dumps({
            "classification":"V3_GRAFANA_HISTORY_BROWSER_DIAGNOSTIC",
            "source_sha":os.environ["GITHUB_SHA"],"absolute_window_ms":absolute_window,
            "dashboards":browser_diagnostics,"production_authorized":False},sort_keys=True,indent=2)+"\n")
        receipt["captures"]=dict(captures)
        receipt["browser_dashboards_qualified"]=len(captures)
        p.write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,locale="en-US",timezone_id="UTC",service_workers="block")
            def fence(route):
                q=route.request; x=urlsplit(q.url)
                # Login and native datasource queries only; no dashboard modifications.
                if (x.scheme,x.netloc)==("http",u.netloc) and (q.method in ("GET","HEAD") or (q.method=="POST" and x.path in ("/login","/api/ds/query"))):
                    route.continue_()
                else: route.abort()
            ctx.route("**/*",fence)
            page=ctx.new_page()
            page.goto(origin+"/login",wait_until="domcontentloaded")
            page.locator('input[name="user"]').fill("admin")
            page.locator('input[name="password"]').fill(password)
            page.get_by_role("button",name=re.compile("log in|sign in",re.I)).click()
            page.wait_for_url(lambda url:"/login" not in urlsplit(url).path,timeout=30000)
            for d in dashboards:
                uid=d["uid"]
                diag={"result":"INCOMPLETE","query_responses":[],"query_requests_failed":0}
                browser_diagnostics[uid]=diag
                # Only record shape/status from actual Grafana query responses.
                # Never export tokens, raw responses, query strings or error bodies.
                expected_expr={t["expr"] for panel in d["panels"] for t in panel.get("targets",[])}
                def observe(response):
                    x=urlsplit(response.url)
                    if (x.scheme,x.netloc,x.path)!=("http",u.netloc,"/api/ds/query") or len(diag["query_responses"])>=40:
                        return
                    item={"http":response.status}
                    try:
                        request=response.request.post_data_json
                        queries=request.get("queries",[])
                        item.update(query_count=len(queries),exact_expr_matches=sum(q.get("expr") in expected_expr for q in queries))
                        data=response.json()
                        results=data.get("results",{})
                        item["results"]=[{"status":v.get("status"),"error_present":bool(v.get("error")),
                            "frames":len(v.get("frames",[])),
                            "non_null_numeric_values":sum(type(value) in (int,float) for frame in v.get("frames",[])
                                for field,values in zip(frame.get("schema",{}).get("fields",[]),frame.get("data",{}).get("values",[]))
                                if field.get("type")=="number" for value in values)}
                            for v in results.values()]
                    except Exception as exc:
                        item["decode_error"]=type(exc).__name__
                    diag["query_responses"].append(item)
                def failed(request):
                    x=urlsplit(request.url)
                    if (x.scheme,x.netloc,x.path)==("http",u.netloc,"/api/ds/query"):
                        diag["query_requests_failed"]+=1
                page.on("response",observe)
                page.on("requestfailed",failed)
                try:
                    # Use the exact recorded absolute interval for both dashboards,
                    # independent of Grafana's last-viewed browser time range.
                    response=page.goto(origin+"/d/"+uid+"?"+urlencode(absolute_window),wait_until="domcontentloaded")
                    require(response is not None and response.ok and urlsplit(page.url).netloc==u.netloc,"dashboard navigation")
                    diag["navigation_http"]=response.status
                    for panel in d["panels"]:
                        expect(page.get_by_text(panel["title"],exact=True).first).to_be_visible(timeout=30000)
                    page.wait_for_timeout(3000)
                    expect(page.get_by_text("No data",exact=True)).to_have_count(0,timeout=30000)
                    raw=page.screenshot(animations="disabled")
                    require(raw.startswith(bytes.fromhex("89504e470d0a1a0a")) and
                            int.from_bytes(raw[16:20],"big")==1920 and int.from_bytes(raw[20:24],"big")==1080,"desktop PNG")
                    name=uid+".png";(root/name).write_bytes(raw);captures[name]=hashlib.sha256(raw).hexdigest()
                    diag["result"]="PASS"
                except Exception as exc:
                    diag.update(result="FAIL",error_type=type(exc).__name__,no_data_panels=page.get_by_text("No data",exact=True).count())
                    if urlsplit(page.url).netloc==u.netloc and urlsplit(page.url).path.startswith("/d/"+uid):
                        raw=page.screenshot(animations="disabled")
                        name=uid+"-diagnostic.png"
                        (root/name).write_bytes(raw)
                        diag["diagnostic_capture_sha256"]=hashlib.sha256(raw).hexdigest()
                    raise
                finally:
                    page.remove_listener("response",observe)
                    page.remove_listener("requestfailed",failed)
                    preserve()
        finally: browser.close()
    require(len(set(captures.values()))==len(dashboards),"distinct views")
    receipt.update(result="PASS",browser_qualified=True,captures=captures,viewport=[1920,1080])
    p.write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")

if __name__=="__main__":
    if sys.argv[1]=="prepare": prepare(Path(sys.argv[2]),Path(sys.argv[3]))
    elif sys.argv[1]=="verify": verify(Path(sys.argv[2]),sys.argv[3],sys.argv[4] if len(sys.argv)==5 else None)
    else: raise ValueError("mode")
