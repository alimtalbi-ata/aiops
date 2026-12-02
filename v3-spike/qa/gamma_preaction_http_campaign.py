"""Exercise the actual GAMMA historical endpoint on the restarted E32 LAB.

No model providers, no live target, no admission or action; not a tenant ACL test.
"""
import argparse
import json
import os
import subprocess
import threading
from contextlib import closing
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler
from dependency_component_archive import digest, require
from dual_model_advisory import NoRedirect
from enterprise_clock import EnterpriseClock
from multidomain_capacity_persistence import port
from http_demo import server

def qualify(prior,output):
    require(os.environ.get("GITHUB_ACTIONS")=="true"
            and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("V3_ROOT")=="/tmp/aiops-v3-ci","disposable hosted LAB required")
    sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    require(sha==os.environ.get("GITHUB_SHA"),"source mismatch")
    saved=json.loads(Path(prior).read_text())
    require(saved["source_sha"]==sha and saved["result"]=="PASS_INTEGRATED_ADVISORY_ONLY"
            and len(saved["cases"])==4,"incomplete or foreign report")
    records=[case["record"] for case in saved["cases"]]
    require(len({r["binding"]["run_id"] for r in records})==4
            and len({r["review_id"] for r in records})==4,"duplicate review identity")
    clock=EnterpriseClock(os.environ["V3_ROOT"])
    def ledger_state():
        with closing(clock.connect()) as db:
            db.execute("PRAGMA query_only=ON")
            return {table: [list(row) for row in db.execute("SELECT * FROM "+table+" ORDER BY 1")]
                    for table in ("ai_preaction_reviews","ai_preaction_attempts")}
    before=ledger_state()
    require(all(len(rows)==4 for rows in before.values()),"unexpected ledger cardinality")
    cp,tp,ep,pp=port("core",810),port("twin",811),port("evidence",812),port("policy",813)
    token=os.environ["V3_LAB_TOKEN"]
    require(len({cp,tp,ep,pp})==4,"invalid service endpoints")
    report={"classification":"V3_E32_ACTUAL_GAMMA_HTTP_READBACK","source_sha":sha,
            "result":"INCOMPLETE","cases":[],"negative_cases":[],
            "historical_only":True,"production_authorized":False,"action_authorized":False}
    def save():
        path=Path(output)
        tmp=path.with_suffix(".tmp")
        tmp.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
        tmp.replace(path)
    save()
    first=records[0]["binding"]
    with server(core_config=(cp,token,first["run_id"]),
                context_config=(tp,ep,"NODE-CI-ROOT",first["incident_id"]),
                enterprise_clock=clock,policy_port=pp) as http:
        require(http.ai_runtime is None,"readback must not configure IA")
        thread=threading.Thread(target=http.serve_forever,daemon=True)
        thread.start()
        origin="http://127.0.0.1:"+str(http.server_port)
        opener=build_opener(ProxyHandler({}),NoRedirect())
        def post(data,headers=None):
            h={"Origin":origin,"Content-Type":"application/json"}
            h.update(headers or {})
            req=Request(origin+"/api/v1/dependency/preaction-readback",
                        data=json.dumps(data).encode(),headers=h)
            with opener.open(req,timeout=10) as res:
                raw=res.read(131073)
                require(res.status==200 and len(raw)<=131072,"unexpected HTTP response")
                return json.loads(raw)
        try:
            for record in records:
                rid=record["binding"]["run_id"]
                expected={"classification":"SYNTHETIC_GAMMA_E32_READBACK",
                          "inference_performed":False,"historical_only":True,**record}
                a=post({"run_id":rid})
                b=post({"run_id":rid,"review_id":record["review_id"]})
                require(a==b==expected and a["action_authorized"] is False
                        and a["live_freshness_attested"] is False
                        and a["production_authorized"] is False
                        and a["operational_decision"]=="DENY","HTTP historical receipt mismatch")
                report["cases"].append({"run_id":rid,"review_id":record["review_id"],
                    "response_sha256":digest(a),"exact_lookup":True,"by_run_lookup":True,
                    "inference_performed":False})
                save()
            rid=first["run_id"]
            cases=[
                ("foreign_review",{"run_id":rid,"review_id":records[1]["review_id"]},{}),
                ("unknown_run",{"run_id":"RUN-"+"0"*16},{}),
                ("foreign_origin",{"run_id":rid},{"Origin":"http://foreign.invalid"}),
                ("foreign_host",{"run_id":rid},{"Host":"foreign.invalid"}),
                ("action_injection",{"run_id":rid,"action_authorized":True},{}),
                ("invalid_content_type",{"run_id":rid},{"Content-Type":"text/plain"}),
            ]
            for name,data,headers in cases:
                try:post(data,headers)
                except HTTPError as exc:
                    require(exc.code==503 and json.loads(exc.read(4096))==
                            {"error":"REQUEST_UNVERIFIED","policy":"DENY"},"unexpected rejection")
                    report["negative_cases"].append({"name":name,"http_status":exc.code,"policy":"DENY"})
                    save()
                else:raise ValueError("unverified request accepted: "+name)
        finally:
            http.shutdown()
            thread.join(10)
            require(not thread.is_alive(),"HTTP server did not stop")
    after=ledger_state()
    require(before==after,"readback mutated review or attempt ledger")
    report.update(result="PASS_ACTUAL_HISTORICAL_HTTP_ONLY",review_count=4,
                  lookup_count=8,rejections=6,ledger_unchanged=True,
                  ledger_sha256=digest(before),model_runtime_configured=False)
    save()

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--prior",required=True)
    p.add_argument("--report",required=True)
    a=p.parse_args()
    qualify(a.prior,a.report)
