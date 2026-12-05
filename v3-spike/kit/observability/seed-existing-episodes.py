"""Materialize the existing E12 model in a fresh dedicated source LAB, paced by real scrapes."""
import json
import os
from pathlib import Path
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

def run(gamma,prom,out):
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
    catalog=call(gamma,"/api/v1/enterprise-scenarios")["scenarios"]
    definitions={r["scenario_id"]:r for r in catalog}
    require(len(definitions)==16,"existing catalog")
    projected=[]
    for tick in range(1,9):
        step=call(gamma,"/api/v1/enterprise-clock/advance",{"expected_tick":tick})
        require(step["tick"]==tick and step["measurement_kind"]=="MODEL_GENERATED"
                and step["production_authorized"] is False and step["operational_decision"]=="DENY","tick scope")
        campaign=call(gamma,"/api/v1/enterprise-clock/capture-scenarios",{"expected_tick":tick})
        require(campaign["state"]=="PUBLISHED" and len(campaign["incidents"])==2,"existing campaign")
        for item in campaign["incidents"]:
            rid=item["run_id"]
            require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid) and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",item["incident_id"]) and len(item["evidence"])==4,"canonical case")
            ctx=call(gamma,"/api/v1/enterprise-context?run_id="+rid)
            spec=definitions[item["scenario_id"]]
            require(ctx["root"]==item["resource"]==spec["resource"] and ctx["observed_outage_established"] is False
                    and ctx["causality_established"] is False,"modeled context")
            require({e["evidence_id"]:e["payload_hash"] for e in ctx["timeline"]}==
                    {e["evidence_id"]:e["payload_hash"] for e in item["evidence"]},"canonical evidence")
            meta=[e["scenario"] for e in ctx["timeline"]]
            require(all(m["classification"]=="MODEL_GENERATED" and m["scenario_id"]==item["scenario_id"]
                        and m["tick"]==tick for m in meta),"scenario identity")
            require({m["phase"]:m["value"] for m in meta if m["phase"] in ("baseline","incident")}==
                    {"baseline":spec["baseline"],"incident":spec["incident"]},"modeled values")
            # Preserve the canonical modeled log/event and topology context, not a new RCA.
            signals={e["scenario"]["phase"]:{"message":e["message"],"occurred_at":e["occurred_at"],
                       "evidence_id":e["evidence_id"]} for e in ctx["timeline"] if e["scenario"]["phase"] in ("log","event")}
            require(set(signals)=={"log","event"} and all(isinstance(s["message"],str) and 0<len(s["message"])<=512
                    and isinstance(s["occurred_at"],str) for s in signals.values()),"modeled signal context")
            exposure={k:sorted(n["node_id"] for n in nodes) for k,nodes in ctx["potential_exposure"].items()}
            require(all(re.fullmatch(r"[a-z_]{1,48}",k) and len(nodes)<=200 and len(set(nodes))==len(nodes)
                        for k,nodes in exposure.items()),"bounded topology scope")
            require(ctx["exposure_semantics"] in ("INDIVIDUAL_ACCESS_ONLY","TOPOLOGICAL_POTENTIAL_ONLY"),"exposure scope")
            projected.append({"run_id":rid,"incident_id":item["incident_id"],"scenario_id":item["scenario_id"],
                "resource":item["resource"],"family":spec["family"],"metric":spec["metric"],"unit":spec["unit"],
                "baseline":spec["baseline"],"incident":spec["incident"],"tick":tick,"evidence":item["evidence"],
                "signals":signals,"potential_exposure":exposure,"exposure_semantics":ctx["exposure_semantics"],
                "reported_user_ids":ctx["reported_user_ids"],"observed_outage_established":False,"causality_established":False})
        # Scrape interval is 10s; do not generate fake historical points.
        time.sleep(11)
    require(len({x["run_id"] for x in projected})==len({x["scenario_id"] for x in projected})==16,"distinct case inventory")
    manifest={"classification":"V3_E12_CANONICAL_MODELED_CASE_PROJECTION","source_sha":os.environ["GITHUB_SHA"],
              "production_authorized":False,"operational_decision":"DENY","cases":projected}
    with out.open("x") as f: json.dump(manifest,f,sort_keys=True)
    print("E12 modeled logical world materialized; 16 canonical cases projected; no observed recovery or production grant.",flush=True)

if __name__=="__main__": run(endpoint(sys.argv[1]),endpoint(sys.argv[2]),Path(sys.argv[3]))
