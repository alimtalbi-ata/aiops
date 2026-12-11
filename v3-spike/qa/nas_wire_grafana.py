"""NAS profile for the existing native history-grafana harnais.
Donor: v3-spike/kit/multiconsole/history-grafana.py at 1a0661b18cabf49f540040b8407827d6c6782520.
Only pinned, historical LAB receipts; no collector, no interpolation, no live telemetry.
"""
import argparse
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

from nas_wire_verify import PHASES, PROTOCOLS, SHA, RUN, match, require, stamp
from nas_wire_observability import GAMMA_ARTIFACT, METRIC, DIMENSIONS, raw_hash, series

DS={"type":"prometheus","uid":"v3-measured-history"}
NAMES={"ontap-nas":"NetApp ONTAP NAS","flashblade":"Everpure FlashBlade","powerscale":"Dell PowerScale / OneFS"}
RETAINED_RUN="RUN-A89D7584FC4D3B36"
RETAINED_GAMMA_SHA="378b964fb4af66ee4db0454fda6566392d577b0c527faae239dc5019ba8c8697"
LABELS={"baseline":"Initial", "fault":"Panne", "still_down":"Vérification 1", "recovered":"Vérification 2"}


def definitions(root, *, retained_powerscale=False):
    r=json.loads((root/"receipt.json").read_text())
    native=json.loads((root/"native-receipt.json").read_text())
    initial=root/"nas-wire.om"
    dump=root/"native-readback.om"
    require(native["result"]=="NAS_GAMMA_PROMETHEUS_NATIVE_PASS" and
            native["gamma_artifact"]==r["gamma_artifact"]==GAMMA_ARTIFACT and
            native["source_export_sha256"]==r["openmetrics_sha256"]==raw_hash(initial.read_bytes()) and
            native["native_readback_sha256"]==raw_hash(dump.read_bytes()) and
            native["wire_replayed"] is False and native["live"] is False and native["production_authorized"] is False,
            "verified NAS Prometheus historical receipt required")
    base=series(initial)
    require(len(base)==len(series(dump))==24 and base==series(dump),"native sample drift")
    rows=r["query_contract"]
    cases=r["cases"]
    require(len(rows)==24 and len(cases)==3 and cases==native["runs"] and
            {c["profile"] for c in cases}==set(NAMES),"NAS inventory")
    panels=[]; checks=[]; times=[]; times_by_run={}
    for i,case in enumerate(cases):
        rid=case["run_id"]; profile=case["profile"]
        require(match(RUN,rid) and match(RUN,case["sim_run_id"]) and match(SHA,case["receipt_sha256"]),"foreign NAS scope")
        for j,protocol in enumerate(PROTOCOLS):
            targets=[]
            for phase in PHASES:
                subset=[s for s in rows if (s["run_id"],s["protocol"],s["phase"])==(rid,protocol,phase)]
                require(len(subset)==1,"missing NAS phase")
                row=subset[0]; d=stamp(row["timestamp_utc"])
                sec=f"{int(d.timestamp())}.{d.microsecond//1000:03d}"
                labels={"scope":"historical_lab","run_id":rid,"sim_run_id":case["sim_run_id"],
                        "profile":profile,"protocol":protocol,"phase":phase,"archive_sha256":case["receipt_sha256"]}
                selector=METRIC+"{"+",".join(f'{k}="{v}"' for k,v in sorted(labels.items()))+"} @ "+sec
                from decimal import Decimal
                expected=base[(tuple(sorted(labels.items())),Decimal(sec))]
                require(row["expression"]==selector and row["expected"]==expected and
                        {k:row[k] for k in DIMENSIONS}==labels,"Grafana contract is not the measured sample")
                check={**labels,"expr":selector,"selector":selector,"expected":int(expected)}
                checks.append(check); times.append(int(d.timestamp()*1000))
                times_by_run.setdefault(rid, []).append(int(d.timestamp()*1000))
                targets.append({"refId":chr(65+len(targets)),"expr":selector,"legendFormat":LABELS[phase],
                                "instant":True,"range":False,"datasource":DS})
            panels.append({"id":i*2+j+1,"title":f"{NAMES[profile]} · {protocol.upper()} · {rid}",
                           "description":"Mesures LAB historiques, pas de télémétrie live ni de baie constructeur.",
                           "type":"stat","datasource":DS,"gridPos":{"x":j*12,"y":i*6,"w":12,"h":6},
                           "targets":targets,
                           "fieldConfig":{"defaults":{"decimals":0,"min":0,"max":1,
                             "mappings":[{"type":"value","options":{"0":{"text":"INDISPONIBLE","color":"red"},"1":{"text":"LECTURE OK","color":"green"}}}]},
                             "overrides":[]},
                           "options":{"reduceOptions":{"values":False,"calcs":["lastNotNull"],"fields":""},
                                      "orientation":"horizontal","textMode":"value_and_name","colorMode":"value","graphMode":"none"}})
    r.update(first_observed_at_ms=min(times),last_observed_at_ms=max(times),
             source_sha="0b7fa950366920a95dc54176ea2954a5ceec512c",archive_sha256=r["gamma_archive_sha256"])
    dashboard={"uid":"v3-nas-history","title":"AIOPS V3 | NAS historique LAB · lectures NFS et SMB",
               "schemaVersion":39,"version":1,"editable":False,"refresh":"","tags":["historical-lab","not-live"],"timezone":"utc",
               "time":{"from":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(min(times)/1000-1)),
                       "to":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(max(times)/1000+2))},"panels":panels}
    if retained_powerscale:
        require(r["gamma_archive_sha256"]==RETAINED_GAMMA_SHA,"unexpected GAMMA origin")
        selected=[c for c in checks if c["run_id"]==RETAINED_RUN]
        require(len(selected)==8 and all(c["profile"]=="powerscale" for c in selected),"one measured PowerScale run required")
        expressions={c["expr"] for c in selected}
        panels=[p for p in panels if all(t["expr"] in expressions for t in p["targets"])]
        require(len(panels)==2,"exact NFS and SMB panels required")
        for i,p in enumerate(panels):
            p["id"]=i+1
            p["gridPos"]["y"]=0
        stamps=times_by_run[RETAINED_RUN]
        r.update(first_observed_at_ms=min(stamps),last_observed_at_ms=max(stamps))
        dashboard.update(uid="v3-nas-powerscale-retained",
                         title="PowerScale — Relecture historique LAB · profil constructeur simulé",
                         panels=panels)
        dashboard["time"]={"from":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(min(stamps)/1000-1)),
                           "to":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(max(stamps)/1000+2))}
        checks=selected
    return r,[dashboard],checks


def prepare(root,config,*,retained_powerscale=False):
    r,dashboards,checks=definitions(root,retained_powerscale=retained_powerscale)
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

def verify(root,origin,prom_origin=None,*,retained_powerscale=False):
    from playwright.sync_api import sync_playwright,expect
    r,dashboards,checks=definitions(root,retained_powerscale=retained_powerscale)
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
        require(len(rows)==1 and {k:rows[0]["metric"].get(k) for k in DIMENSIONS}=={k:first[k] for k in DIMENSIONS},
                "startup sample inventory")
        require(float(rows[0]["value"][1])==first["expected"],"startup sample value")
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
                require([(p["title"],[t["expr"] for t in p["targets"]]) for p in actual["panels"]]==
                        [(p["title"],[t["expr"] for t in p["targets"]]) for p in d["panels"]],"panel contract")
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
        samples=query(c["expr"])
        require(len(samples)==1 and float(samples[0]["value"][1])==c["expected"] and
                {k:samples[0]["metric"].get(k) for k in DIMENSIONS}=={k:c[k] for k in DIMENSIONS},"panel value or scope")
    receipt={"classification":"V3_NATIVE_GRAFANA_NAS_HISTORY","source_sha":os.environ["GITHUB_SHA"],
             "historical_source_sha":r["source_sha"],"archive_sha256":r["archive_sha256"],
             "query_count":len(checks),"raw_samples_verified":24,"panels":sum(len(d["panels"]) for d in dashboards),"unique_metric_panels":sum(len(d["panels"]) for d in dashboards),"result":"API_PASS",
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
            blocked_paths=[]
            def query_path(path):
                return path=="/api/ds/query" or re.fullmatch(r"/apis/query[.]grafana[.]app/v0alpha1/namespaces/[a-z0-9-]{1,48}/query",path)
            def fence(route):
                q=route.request; x=urlsplit(q.url)
                # Same-origin data requests only, including the native unified query transport.
                local=(x.scheme,x.netloc)==("http",u.netloc)
                if local and (q.method in ("GET","HEAD") or (q.method=="POST" and (x.path=="/login" or query_path(x.path)))):
                    route.continue_()
                else:
                    if local and len(blocked_paths)<24 and re.fullmatch(r"/[A-Za-z0-9_./-]{1,120}",x.path):
                        blocked_paths.append([q.method,x.path])
                    route.abort()
            ctx.route("**/*",fence)
            page=ctx.new_page()
            page.goto(origin+"/login",wait_until="domcontentloaded")
            page.locator('input[name="user"]').fill("admin")
            page.locator('input[name="password"]').fill(password)
            page.get_by_role("button",name=re.compile("log in|sign in",re.I)).click()
            page.wait_for_url(lambda url:"/login" not in urlsplit(url).path,timeout=30000)
            for d in dashboards:
                uid=d["uid"]
                diag={"result":"INCOMPLETE","query_responses":[],"query_requests_failed":0,"blocked_paths":blocked_paths}
                seen_exact=set()
                expected_values={x["expr"]:x["expected"] for x in checks}
                browser_diagnostics[uid]=diag
                # Only record shape/status from actual Grafana query responses.
                # Never export tokens, raw responses, query strings or error bodies.
                expected_expr={t["expr"] for panel in d["panels"] for t in panel["targets"]}
                def observe(response):
                    x=urlsplit(response.url)
                    if (x.scheme,x.netloc)!=("http",u.netloc) or not query_path(x.path) or len(diag["query_responses"])>=40:
                        return
                    item={"http":response.status}
                    try:
                        request=response.request.post_data_json
                        queries=request.get("queries",[])
                        item.update(query_count=len(queries),exact_expr_matches=sum(q.get("expr") in expected_expr for q in queries))
                        data=response.json()
                        results=data.get("results",{})
                        for q in queries:
                            expr=q.get("expr")
                            item_result=results.get(q.get("refId"),{})
                            values=[value for f in item_result.get("frames",[])
                                    for field, column in zip(f.get("schema",{}).get("fields",[]),f.get("data",{}).get("values",[]))
                                    if field.get("type")=="number" for value in column]
                            if expr in expected_expr and not item_result.get("error") and len(values)==1 and values[0]==expected_values[expr]:
                                seen_exact.add(expr)
                        diag["exact_numeric_series_verified"]=len(seen_exact)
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
                    if (x.scheme,x.netloc)==("http",u.netloc) and query_path(x.path):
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
                    expect(page.get_by_text("LECTURE OK", exact=True).first).to_be_visible(timeout=30000)
                    expect(page.get_by_text("INDISPONIBLE", exact=True).first).to_be_visible(timeout=30000)
                    for _ in range(60):
                        if seen_exact==expected_expr:break
                        page.wait_for_timeout(500)
                    require(seen_exact==expected_expr,"not all native panel queries returned exact values")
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
    require(len(captures)==len(dashboards) and len(set(captures.values()))==len(dashboards),"distinct views")
    receipt.update(result="PASS",browser_qualified=True,captures=captures,viewport=[1920,1080])
    p.write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retained-powerscale",action="store_true")
    sub=parser.add_subparsers(dest="mode",required=True)
    prep=sub.add_parser("prepare")
    prep.add_argument("root",type=Path)
    prep.add_argument("config",type=Path)
    check=sub.add_parser("verify")
    check.add_argument("root",type=Path)
    check.add_argument("origin")
    check.add_argument("prom_origin",nargs="?")
    args=parser.parse_args()
    if args.mode=="prepare":
        prepare(args.root,args.config,retained_powerscale=args.retained_powerscale)
    else:
        verify(args.root,args.origin,args.prom_origin,retained_powerscale=args.retained_powerscale)
