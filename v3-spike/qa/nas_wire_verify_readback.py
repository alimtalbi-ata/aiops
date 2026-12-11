"""Use archived wire receipts from one pinned CI job, no incident replay."""
import json
import os
import re
import subprocess
import sys
import threading
from collections import defaultdict
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request

from evidence_retrieval import index_references
from enterprise_context import Graph, normalize
from http_demo import server
from lab_context import get
from multidomain_capacity_persistence import NoRedirect, port
from nas_wire_verify import ROOT, PROFILES, archive_rows, require

JOB = 149919382971
SOURCE_RUN = 48766478857
SHA = "767a89a6082c37828aa1b9868fad0908d2d7f54b"


def build_plan(log):
    groups = defaultdict(list)
    markers = 0
    for line in log.splitlines():
        m = re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z (\{.*\})\s*',line)
        if not m:
            continue
        if m[1].startswith('{"schema":"aiops-nas-wire-lab/v1"'):
            row=json.loads(m[1])
            groups[row["sim_run_id"]].append(row)
        if m[1].startswith('{"result":"NAS_MODEL_WIRE_BOUND_PASS"'):
            require(json.loads(m[1])=={"result":"NAS_MODEL_WIRE_BOUND_PASS","lab_runs":3,
                                      "canonical_verify_written":False,"production_authorized":False}, "foreign source verdict")
            markers += 1
    require(markers==1 and len(groups)==3 and {rows[0]["profile"] for rows in groups.values()}==PROFILES, "wire log inventory")
    return [(rid, *archive_rows(rows)) for rid,rows in groups.items()]


def qualify(log, capture_output=None):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("V3_ROOT")=="/tmp/aiops-nas-verify-ci"
            and subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()==os.getenv("GITHUB_SHA"),
            "disposable exact-checkout LAB required")
    plan=build_plan(log)
    cp,tp,ep=port("core",810),port("twin",811),port("evidence",812)
    token=os.environ["V3_LAB_TOKEN"]
    graph=Graph(get(tp,"/api/twin/graph"))
    for _,rows,_ in plan:
        for row in rows:
            graph.validate_signal(ROOT,normalize(row["enterprise"],"event"))
    results=[]
    proofs=[]
    with server(core_config=(cp,token,"RUN-CI-CONTEXT"),
                context_config=(tp,ep,"NODE-CI-ROOT","INC-CI-CONTEXT")) as gamma:
        thread=threading.Thread(target=gamma.serve_forever,daemon=True)
        thread.start()
        origin=f"http://127.0.0.1:{gamma.server_port}"
        opener=build_opener(ProxyHandler({}),NoRedirect())
        def call(path, rows=None):
            req=Request(origin+path,data=None if rows is None else json.dumps(rows).encode(),
                        headers={"Origin":origin,"Content-Type":"application/json"})
            with opener.open(req,timeout=30) as reply:
                return json.load(reply)
        try:
            for sim_run, rows, archive_hash in plan:
                publication=call("/api/v1/ingest/create",rows)
                run=publication["core"]["run"]
                rid=run["run_id"]
                require(run["mode"]=="DEMO" and rid!=sim_run and publication["production_authorized"] is False,"invalid Core scope")
                path="/api/v1/component-verification?run_id="+rid
                verified=call(path)
                require(verified==call(path) and verified["run_id"]==rid and verified["incident_id"]==run["incident_id"]
                        and verified["sim_run_id"]==sim_run and verified["receipt_sha256"]==archive_hash
                        and len(index_references(verified["evidence"]))==5
                        and index_references(verified["evidence"])==index_references(publication["stored_evidence"])
                        and verified["prior_verification"]=="NOT_RECOVERED" and verified["component_verdict"]=="RECOVERED"
                        and all(verified[k] is False for k in ("fresh_post_action_observation","worker_action_verified",
                                 "learn_eligible","action_authorized","production_authorized")), "wrong Verify result")
                proofs.append(verified)
                results.append({k:verified[k] for k in ("run_id","sim_run_id","profile","protocol","incident_id",
                                "receipt_sha256","prior_verification","component_verdict","evidence")})
            try:
                call("/api/v1/component-verification?run_id="+plan[0][0])
            except HTTPError as exc:
                require(exc.code==503 and json.load(exc)["error"]=="COMPONENT_VERIFY_UNVERIFIED","foreign-run refusal")
            else:
                raise ValueError("simulator Run must not pass as Core Run")
            if capture_output is not None:
                from nas_wire_gamma_browser import capture
                capture(origin, proofs, capture_output, os.environ["GITHUB_SHA"])
        finally:
            gamma.shutdown()
            thread.join(5)
    require(len({x["run_id"] for x in results})==3,"duplicate Core Runs")
    return {"result":"NAS_WIRE_ARCHIVE_VERIFY_READBACK_PASS","historical":True,"wire_replayed":False,
            "source_wire_run":SOURCE_RUN,"source_wire_job":JOB,"production_authorized":False,"cases":results}


if __name__=="__main__":
    require(len(sys.argv) in (2,3), "pinned source job log and optional capture directory")
    print(json.dumps(qualify(Path(sys.argv[1]).read_text(),sys.argv[2] if len(sys.argv)==3 else None),sort_keys=True))
