"""Publish the pinned SMB capacity archive to the existing disposable Twin/Core bench."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request
from zipfile import ZipFile

from core_ingest import create_and_persist
from enterprise_context import Graph, digest, normalize
from evidence_retrieval import index_references
from http_demo import server
from lab_context import get
from multidomain_capacity_persistence import NoRedirect, port
from nas_capacity_diagnostic import ARTIFACT_ID, ARCHIVE_SHA, controls, need, replay, sha
from nas_twin_bench import ROOT, graph_binding, graph_sha

SOURCE="lab-nas-capacity-archive"

def rows_from(path):
    report=replay(path)
    need(report["diagnostic"]=="LAB_VOLUME_SATURATION_SUPPORTED" and controls()==6,"unproved capacity source")
    records=[]
    with ZipFile(path) as z:
        for phase in ("baseline","fill","fault","still-full","reclaim","recovered"):
            raw=z.read(phase+"-volume.json")
            witness=json.loads(raw)
            row={"p":phase,"f":witness["after"]["available_bytes"],"v":sha(raw)}
            finding=next((x for x in report["observations"] if x["phase"]==phase),None)
            if finding is not None:
                row.update({"s":finding["raw_cli_stdout_sha256"],"e":finding["raw_cli_stderr_sha256"],
                            "rc":finding["raw_cli_exit"]})
            elif phase=="fill":
                row["errno"]=witness["observed_errno"]
            stamp=datetime.fromisoformat(witness["recorded_at"]).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            message=json.dumps(row,sort_keys=True,separators=(",",":"))
            need(len(message)<=256,"capacity evidence exceeds event contract")
            records.append({"id":f"nas-capacity-{ARCHIVE_SHA[:24]}-{len(records)}","kind":"event","source":SOURCE,
                            "resource":ROOT,"tenant":"synthetic-demo","synthetic":True,
                            "severity":"critical" if phase in ("fill","fault","still-full") else "warning",
                            "enterprise":{"asset_id":ROOT,"occurred_at":stamp,"message":message}})
    return report, records

def run(path):
    need(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
         and os.getenv("V3_ROOT")=="/tmp/aiops-nas-capacity-twin-bench"
         and subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()==os.getenv("GITHUB_SHA"),
         "disposable exact-checkout LAB required")
    report,records=rows_from(path)
    cp,tp,ep=port("core",810),port("twin",811),port("evidence",812)
    token=os.environ["V3_LAB_TOKEN"]
    graph=Graph(get(tp,"/api/twin/graph")); initial=graph_sha(graph)
    relation=graph_binding(graph)
    for row in records:
        graph.validate_signal(ROOT,normalize(row["enterprise"],"event"))
    publication=create_and_persist(records,cp,token,ep)
    core=publication["core"]["run"]; rid=core["run_id"]
    refs=index_references(publication["stored_evidence"])
    need(core["mode"]=="DEMO" and len(refs)==6 and publication["production_authorized"] is False,
         "unexpected Core publication")
    with server(core_config=(cp,token,"RUN-CI-CONTEXT"),
                context_config=(tp,ep,"NODE-CI-ROOT","INC-CI-CONTEXT")) as gamma:
        thread=threading.Thread(target=gamma.serve_forever,daemon=True);thread.start()
        origin=f"http://127.0.0.1:{gamma.server_port}"
        opener=build_opener(ProxyHandler({}),NoRedirect())
        def call(route):
            with opener.open(Request(origin+route,headers={"Origin":origin}),timeout=30) as reply:
                return json.load(reply)
        try:
            context_path="/api/v1/incident-context/dynamic?run_id="+rid
            output=call(context_path)
            twin, context=output["enterprise_context"],output["context"]
            need(twin==call(context_path)["enterprise_context"] and output["core"]["run"]==core
                 and context["run_id"]==twin["run_id"]==rid and twin["incident_id"]==core["incident_id"]
                 and context["policy"]=="DENY" and context["root"]==twin["root"]==ROOT
                 and output["production_authorized"] is False and twin["production_authorized"] is False
                 and twin["observed_outage_established"] is False and twin["causality_established"] is False
                 and twin["exposure_semantics"]=="TOPOLOGICAL_POTENTIAL_ONLY"
                 and twin["topology_sha256"]==initial and not twin.get("scenario_bindings"),
                 "historical fixture promoted to production, modeled case, or different Run")
            timeline=twin["timeline"]
            need(index_references(timeline)==index_references(context["evidence"])==refs
                 and all(x["source"]=="event:"+SOURCE for x in timeline),"foreign Twin Evidence")
            for route, expected in (("/api/v1/component-verification?run_id="+rid, "COMPONENT_VERIFY_UNVERIFIED"),
                                    ("/api/v1/incident-context/dynamic?run_id="+str(ARTIFACT_ID), None)):
                try:
                    call(route)
                except HTTPError as e:
                    # An invalid Run syntax can be rejected locally before Core.
                    need((e.code==503 and json.load(e)["error"]==expected) if expected else e.code in (400,503),
                         "unexpected verification refusal")
                else:
                    raise ValueError("archive accepted as a live Verify result or a Core Run")
        finally:
            gamma.shutdown();thread.join(5)
    need(graph_sha(Graph(get(tp,"/api/twin/graph")))==initial,"Twin topology mutated")
    return {"result":"NAS_CAPACITY_TWIN_CORE_BENCH_PASS","source_sha":os.getenv("GITHUB_SHA"),
            "source":report["source"],"new_demo_run_id":rid,"incident_id":core["incident_id"],
            "evidence_count":len(refs),"evidence_sha256":digest(sorted(refs.items())),
            "topology_sha256":initial,"projection":relation,
            "fixture_asset_relationship":"HISTORICAL_LAB_FIXTURE_REFERENCED_TO_TWIN_NOT_PHYSICAL_ASSET",
            "model_relationship":report["twin_reference"],"diagnostic":report["diagnostic"],
            "historical_initial":report["initial_verification"],"historical_final":report["final_verification"],
            "canonical_component_verify":"REFUSED","stable_readbacks":2,"historical_only":True,
            "wire_replayed":False,"action_authorized":False,"production_authorized":False}

if __name__=="__main__":
    need(len(sys.argv)==2,"exact native capacity ZIP required")
    print(json.dumps(run(Path(sys.argv[1])),sort_keys=True))
