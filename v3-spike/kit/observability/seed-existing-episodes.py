"""Materialize the existing E12 model in a fresh dedicated source LAB, paced by real scrapes."""
import json
import os
import re
import sys
import time
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler, Request

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def require(ok,message):
    if not ok: raise RuntimeError(message)

def endpoint(s):
    u=urlsplit(s)
    require(u.scheme=="http" and u.hostname=="127.0.0.1" and u.port not in (None,7770,7777,7790)
            and s==f"http://127.0.0.1:{u.port}","dedicated loopback")
    return s

def run(gamma,prom):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("GITHUB_REF_NAME")=="v3-spike/po-shared-runtime-20261204"
            and os.getuid()!=0,"disposable convergence LAB only")
    opener=build_opener(ProxyHandler({}),NoRedirect())
    def call(base,path,data=None):
        req=Request(base+path,data=None if data is None else json.dumps(data).encode(),
                    headers={"Origin":base,"Content-Type":"application/json"})
        with opener.open(req,timeout=30) as resp:
            raw=resp.read(4194305)
            require(resp.status==200 and len(raw)<=4194304,"bounded response")
            return json.loads(raw)
    initial=call(gamma,"/api/v1/enterprise-clock")
    require(initial["current_tick"]==0 and initial["pending"] is False
            and initial["production_authorized"] is False,"fresh logical world required")
    for attempt in range(60):
        try:
            rows=call(prom,"/api/v1/targets")["data"]["activeTargets"]
            require(len(rows)==5 and all(r["health"]=="up" for r in rows),"baseline scrapes")
            break
        except (OSError,ValueError,KeyError,RuntimeError):
            if attempt==59: raise
            time.sleep(2)
    for tick in range(1,9):
        step=call(gamma,"/api/v1/enterprise-clock/advance",{"expected_tick":tick})
        require(step["tick"]==tick and step["measurement_kind"]=="MODEL_GENERATED"
                and step["production_authorized"] is False and step["operational_decision"]=="DENY","tick scope")
        campaign=call(gamma,"/api/v1/enterprise-clock/capture-scenarios",{"expected_tick":tick})
        require(campaign["state"]=="PUBLISHED" and len(campaign["incidents"])==2,"existing campaign")
        for item in campaign["incidents"]:
            require(re.fullmatch(r"RUN-[A-F0-9]{16}",item["run_id"]) and len(item["evidence"])==4,"canonical case")
        # Scrape interval is 10s; do not generate fake historical points.
        time.sleep(11)
    print("E12 modeled logical world materialized; no observed recovery or production grant.",flush=True)

if __name__=="__main__": run(endpoint(sys.argv[1]),endpoint(sys.argv[2]))
