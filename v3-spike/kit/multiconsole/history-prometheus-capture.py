"""Capture actual Prometheus table results for recorded LAB proxy batches only."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler
from playwright.sync_api import sync_playwright
from importlib import import_module

load=import_module("history-grafana").load

def require(ok,msg):
    if not ok:
        raise ValueError(msg)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def main(root,origin):
    e32=os.getenv("GITHUB_REF_NAME") in ("qa/v3-convergence-e32-receipt-20261207","archive/v3-e32-central-negative-observability-20261208","archive/v3-e32-negative-grafana-rich-20261208")
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and (e32 or os.getenv("GITHUB_REF_NAME")=="v3-spike/po-shared-runtime-20261204") and os.getuid()!=0,"disposable CI only")
    u=urlsplit(origin)
    require(origin==f"http://127.0.0.1:{u.port}" and u.port not in (None,7770,7777,7790),"loopback")
    r,groups=load(root)
    g=json.loads((root/"grafana-history-receipt.json").read_text())
    require(g["result"]=="PASS" and g["source_sha"]==os.environ["GITHUB_SHA"] and g["archive_sha256"]==r["archive_sha256"]
            and g["browser_qualified"] is True and g["production_authorized"] is False,"qualified Grafana receipt")
    require(r.get("classification")=="V3_E32_HISTORICAL_AGGREGATE_TSDB_EXPORT_ONLY" if e32 else r["same_recorded_runs_across_gamma_glpi_mattermost_temporal"] is True,"historical scope")
    end=r["last_observed_at_ms"]
    sec,ms=divmod(end,1000)
    span=(end-r["first_observed_at_ms"])//1000+2
    require(0<span<=3600,"bounded campaign time")
    opener=build_opener(ProxyHandler({}),NoRedirect())
    def get(path):
        with opener.open(origin+path,timeout=10) as response:
            raw=response.read(4194305)
            require(response.status==200 and len(raw)<=4194304,"native response")
            return json.loads(raw)
    require(get("/api/v1/targets")["data"]["activeTargets"]==[],"historical TSDB must not scrape")
    receipt={"classification":"V3_NATIVE_PROMETHEUS_MEASURED_CONSOLE","source_sha":os.environ["GITHUB_SHA"],
             "historical_source_sha":r["source_sha"],"archive_sha256":r["archive_sha256"],
             **({"timestamp_semantics":r["timestamp_semantics"]} if e32 else {"campaign_binding_sha256":r["campaign_binding_sha256"],"campaign_report_sha256":r["campaign_report_sha256"]}),
             "historical_only":True,"live_runtime_bound":False,"production_authorized":False,
             "result":"INCOMPLETE","captures":{},"queries":[],"browser_qualified":False}
    dest=root/"prometheus-console"
    dest.mkdir(exist_ok=False)
    def save(): (dest/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    save()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            for family in (("CACHE_CONNECTION_FAILURE",) if e32 else ("VCENTER_API_DOWN","NAS_PROTOCOL_UNAVAILABLE","NETWORK_PACKET_LOSS")):
                expected={}
                for (kind,verdict,rid),rows in groups.items():
                    if kind==family:
                        for phase in ("baseline","incident","after"):
                            batch=[x for x in rows if x["phase"]==phase]
                            require(len(batch)==(1 if e32 else 5),"probe inventory")
                            expected[(rid,kind,verdict,phase)]=sum(x["success"] for x in batch)
                require(len(expected)==(3 if e32 else 6),"phase inventory")
                # A range over the actual recorded interval includes every batch.
                # Unique phase/sample labels contain exactly one recorded point.
                expr=('sum by (run_id,incident_type,verdict,phase) (last_over_time('+
                      ('aiops_e32_historical_batch_probe_successes' if e32 else 'aiops_history_probe_success')+'{scope="historical_lab",source_sha="'+r["source_sha"]+
                      '",incident_type="'+family+'"}['+str(span)+'s] @ '+f"{sec}.{ms:03d}"+'))')
                def verify_result(doc):
                    require(doc["status"]=="success" and doc["data"]["resultType"]=="vector","native query")
                    rows=doc["data"]["result"]
                    found={tuple(x["metric"][k] for k in ("run_id","incident_type","verdict","phase")):float(x["value"][1]) for x in rows}
                    require(len(rows)==len(expected) and found==expected,"same recorded phase values")
                verify_result(get("/api/v1/query?"+urlencode({"query":expr})))
                qproof={"incident_type":family,"expr":expr,"run_ids":sorted({x[0] for x in expected}),"api_verified":True,
                        "browser_verified":False,"blocked_nonread":0}
                receipt["queries"].append(qproof);save()
                ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                        service_workers="block",accept_downloads=False,locale="en-US",timezone_id="UTC")
                try:
                    def fence(route):
                        q=route.request; x=urlsplit(q.url)
                        local=(x.scheme,x.netloc)==("http",u.netloc)
                        read= q.method in ("GET","HEAD")
                        if local and q.method=="POST" and x.path in ("/api/v1/query","/api/v1/parse_query"):
                            # Native UI may use form POST for PromQL; only exact
                            # historical query allowed, never arbitrary mutation.
                            read=parse_qs(q.post_data or "").get("query")==[expr]
                        if local and read:
                            route.continue_()
                        else:
                            qproof["blocked_nonread"]+=1
                            route.abort()
                    ctx.route("**/*",fence)
                    ctx.route_web_socket("**/*",lambda ws:ws.close())
                    page=ctx.new_page()
                    matches=[]
                    def observe(response):
                        x=urlsplit(response.url)
                        if (x.scheme,x.netloc,x.path)!=("http",u.netloc,"/api/v1/query"): return
                        params=parse_qs(x.query) if response.request.method=="GET" else parse_qs(response.request.post_data or "")
                        if params.get("query")!=[expr]: return
                        try:
                            require(response.ok,"browser HTTP")
                            verify_result(response.json())
                            matches.append(True)
                        except Exception:
                            matches.append(False)
                    page.on("response",observe)
                    nav=page.goto(origin+"/query?"+urlencode({"g0.expr":expr,"g0.tab":"table"}),wait_until="domcontentloaded",timeout=30000)
                    require(nav is not None and nav.ok and urlsplit(page.url).netloc==u.netloc,"native query navigation")
                    page.wait_for_function("(ids)=>ids.every(id=>document.body.innerText.includes(id))",arg=qproof["run_ids"],timeout=30000)
                    require(matches and all(matches),"browser query exact response")
                    text=page.locator("body").inner_text()
                    require(all(x in text for x in (("NOT_RECOVERED" if os.getenv("GITHUB_REF_NAME") in ("archive/v3-e32-central-negative-observability-20261208","archive/v3-e32-negative-grafana-rich-20261208") else "RECOVERED","baseline","incident","after") if e32 else ("RECOVERED","NOT_RECOVERED","baseline","incident","after"))),"visible results")
                    png=page.screenshot(animations="disabled")
                    require(png[:8]==b"\x89PNG\r\n\x1a\n" and int.from_bytes(png[16:20],"big")==1920 and int.from_bytes(png[20:24],"big")==1080,"desktop PNG")
                    name=family.lower()+".png";(dest/name).write_bytes(png)
                    receipt["captures"][name]=hashlib.sha256(png).hexdigest()
                    qproof.update(browser_verified=True,matched_query_responses=len(matches))
                except Exception as exc:
                    qproof["error_type"]=type(exc).__name__
                    raise
                finally:
                    ctx.close();save()
        finally: browser.close()
    require(len(set(receipt["captures"].values()))==(1 if e32 else 3) and all(q["browser_verified"] for q in receipt["queries"]),"complete distinct captures")
    receipt.update(result="PASS",browser_qualified=True,viewport=[1920,1080],native_phase_rows=3 if e32 else 18)
    save()

if __name__=="__main__": main(Path(sys.argv[1]),sys.argv[2])
