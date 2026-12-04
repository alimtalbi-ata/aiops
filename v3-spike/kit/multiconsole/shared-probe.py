"""Cross-console readback on a single source LAB. No product qualification transfer."""
import base64,json,os,re,sys,time
from pathlib import Path
from urllib.parse import urlsplit,urlencode
from urllib.request import build_opener,ProxyHandler,HTTPRedirectHandler,Request

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):
        return None

def require(ok,msg):
    if not ok: raise RuntimeError(msg)

def endpoint(s):
    u=urlsplit(s)
    require(u.scheme=="http" and u.hostname=="127.0.0.1" and u.port not in (None,7770,7777,7790)
            and s==f"http://127.0.0.1:{u.port}","loopback")
    return s

def get(s,path,headers=None):
    with build_opener(ProxyHandler({}),NoRedirect()).open(Request(s+path,headers=headers or {}),timeout=10) as r:
        raw=r.read(4194305)
        require(r.status==200 and len(raw)<=4194304,"bounded response")
        return json.loads(raw)

def main():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("GITHUB_REF_NAME")=="v3-spike/po-shared-runtime-20261204" and os.getuid()!=0,"CI only")
    gamma,prom,graf,am,n8,out=sys.argv[1:]
    gamma,prom,graf,am,n8=map(endpoint,(gamma,prom,graf,am,n8))
    p=Path(out)
    load=lambda f:json.loads((p/f).read_text())
    sha=os.environ["GITHUB_SHA"]
    rows=[json.loads(x) for x in (p/"services.jsonl").read_text().splitlines()]
    require(len(rows)==19 and len({r["container_id"] for r in rows})==19,"19 co-running containers")
    for x in ("glpi.json","mattermost.json"):
        d=load(x)
        require(d["source_sha"]==sha and d["result"]=="PASS" and d["run_id"]=="RUN-CI-CONTEXT"
                and d["evidence_count"]==2 and d["production_authorized"] is False,"shared canonical context")
    temporal=load("temporal-ui.json")
    require(temporal["result"]=="PASS" and temporal["core_business_state"]=="BLOCKED" and temporal["activity_completions"]==2,"temporal readback")
    ctx=get(gamma,"/api/v1/incident-context")
    require(ctx["core"]["run"]["run_id"]=="RUN-CI-CONTEXT" and len(ctx["context"]["evidence"])==2 and ctx["context"]["policy"]=="DENY","GAMMA canonical context")
    auth={"Authorization":"Basic "+base64.b64encode(("admin:"+os.environ["V3_GRAFANA_PASSWORD"]).encode()).decode()}
    expected=load("core-counts.json")
    for i in range(60):
        try:
            targets=get(prom,"/api/v1/targets")["data"]["activeTargets"]
            require({t["labels"]["job"] for t in targets}=={"v3-core","v3-twin","v3-evidence","v3-policy","v3-worker"}
                    and len(targets)==5 and all(t["health"]=="up" for t in targets),"five healthy scrapes")
            for name,count in expected.items():
                q="?"+urlencode({"query":name+'{job="v3-core"}'})
                for url,path,headers in ((prom,"/api/v1/query",None),(graf,"/api/datasources/proxy/uid/v3-lab-prometheus/api/v1/query",auth)):
                    series=get(url,path+q,headers)["data"]["result"]
                    require(len(series)==1 and float(series[0]["value"][1])==count,"cross-store metric "+name)
            require(not get(am,"/api/v2/alerts/groups"),"unexpected active alerts")
            get(n8,"/healthz")
            break
        except Exception:
            if i==59: raise
            time.sleep(2)
    result={"classification":"V3_SHARED_SOURCE_MULTICONSOLE_GATE","source_sha":sha,"result":"PASS",
            "canonical_seed_run":"RUN-CI-CONTEXT","intake_run":load("intake.json")["run_id"],
            "temporal_boundary_run":temporal["workflow_id"],"core_counts":expected,
            "co_running_containers":len(rows),"scrape_targets":5,"metric_comparisons":8,
            "gamma_readback":True,"glpi_readback":True,"mattermost_chatops_readback":True,
            "n8n_ui_health_only":True,"alertmanager_baseline_only":True,"model_inference_qualified":False,
            "single_incident_across_all_consoles":False,"enterprise_runtime_qualified":False,
            "production_authorized":False}
    (p/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__": main()
