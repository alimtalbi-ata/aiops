"""Existing Twin with distinct model and measured NAS evidence in a disposable bench."""
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import threading
from time import perf_counter_ns
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request

from core_ingest import create_and_persist
from enterprise_context import Graph, normalize, digest, P
from enterprise_datacenter_scenarios import batch, VERSION
from evidence_retrieval import index_references
from http_demo import server
from lab_context import get
from multidomain_capacity_persistence import NoRedirect, port
from nas_cli_dossier_readback import read_plan
from nas_cli_archive import ROOT, ORIGINAL_ARTIFACT, require

MODELED_ROOT=P+"NAS-LYO"
SITE="LYO"
ROOT_KIND={ROOT:"storage",MODELED_ROOT:"nas_share"}
MODEL_ID="NAS_QUOTA_EXHAUSTION"
RUNS_PER_CASE=3


def graph_binding(g):
    infra=P+"INFRA-LYO"
    require(ROOT!=MODELED_ROOT and all(g.nodes[r]["site"]==SITE and g.nodes[r]["type"]==ROOT_KIND[r]
            for r in ROOT_KIND) and all(any(e[:3]==(infra,r,"contains") for e in g.edges) for r in ROOT_KIND),
            "unverified Twin relation")
    return {"reference_only":True,"relation":"SAME_SITE_RELATED_NOT_EQUIVALENT",
            "observed_archive_root":ROOT,"modeled_nas_root":MODELED_ROOT,"site":SITE,"shared_infrastructure":infra}


def context_binding(output, expected_run, expected, graph_hash, *, modeled):
    root=MODELED_ROOT if modeled else ROOT
    context, core, twin=output["context"],output["core"]["run"],output["enterprise_context"]
    require(core==expected_run and core["mode"]=="DEMO" and core["run_id"]==context["run_id"]==twin["run_id"]
            and core["incident_id"]==twin["incident_id"] and output["production_authorized"] is False
            and context["policy"]=="DENY" and context["root"]==twin["root"]==root
            and twin["observed_outage_established"] is False and twin["causality_established"] is False
            and twin["production_authorized"] is False and twin["exposure_semantics"]=="TOPOLOGICAL_POTENTIAL_ONLY"
            and twin["topology_sha256"]==graph_hash,"unverified topology/readback identity")
    timeline=twin["timeline"]
    require(index_references(timeline)==index_references(context["evidence"])==expected,
            "cross-case or incomplete Evidence")
    if modeled:
        bindings=twin.get("scenario_bindings",[])
        require(len(bindings)==1,"one modeled quota binding required")
        d=bindings[0]
        require(d["scenario_id"]==MODEL_ID and all(x.get("scenario",{}).get("campaign")==VERSION for x in timeline),
                "wrong modeled quota case")
        require(d["classification"]=="MODEL_GENERATED_SCENARIO_READBACK" and d["state"]=="COMPLETE_MODELED_WINDOW"
                and d["relationship"]=="RELATED_NOT_EQUIVALENT" and d["measurement_performed"] is False
                and d["action_authorized"] is False and len(expected)==4,"quota became a real measurement")
        require(d["metric"]=="quota_free_bytes" and
                [(p["phase"],p["value"]) for p in d["phases"]]==[("baseline",1073741824),("incident",0),("log",None),("event",None)],
                "modeled quota evidence drift")
    else:
        require(not twin.get("scenario_bindings") and len(expected)==9
                and all(x["source"]=="event:lab-nas-cli-archive" and "scenario" not in x for x in timeline),
                "measured archive reclassified as model")
    return twin


def graph_sha(graph):
    return digest({"nodes":sorted(graph.nodes.values(),key=lambda n:n["node_id"]),"edges":sorted(graph.edges)})


def run(archive):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("V3_ROOT")=="/tmp/aiops-nas-twin-bench"
            and subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()==os.getenv("GITHUB_SHA"),
            "disposable exact-checkout LAB required")
    plan=read_plan(archive)
    cp,tp,ep=port("core",810),port("twin",811),port("evidence",812)
    token=os.environ["V3_LAB_TOKEN"]
    graph=Graph(get(tp,"/api/twin/graph")); initial=graph_sha(graph)
    relation=graph_binding(graph)
    cases=[(False,sim,h,rows) for sim,_,_,h,rows in plan]
    fixture=batch(MODEL_ID,1,"2026-12-11T12:00:00Z")
    cases.append((True,None,None,fixture))
    for model,_,_,rows in cases:
        for row in rows:
            graph.validate_signal(MODELED_ROOT if model else ROOT,normalize(row["enterprise"],row["kind"]))

    reports=[];ref_ids=set(); core_ids=set(); refusals=0
    with server(core_config=(cp,token,"RUN-CI-CONTEXT"),
                context_config=(tp,ep,"NODE-CI-ROOT","INC-CI-CONTEXT")) as gamma:
        thread=threading.Thread(target=gamma.serve_forever,daemon=True);thread.start()
        origin=f"http://127.0.0.1:{gamma.server_port}"
        opener=build_opener(ProxyHandler({}),NoRedirect())
        def call(path):
            with opener.open(Request(origin+path,headers={"Origin":origin}),timeout=30) as reply:
                return json.load(reply)
        try:
            for modeled,sim,h,events in cases:
                p=create_and_persist(events,cp,token,ep)
                core=p["core"]["run"]; rid=core["run_id"]
                require(rid not in core_ids and p["production_authorized"] is False,"duplicate or foreign Core Run")
                core_ids.add(rid)
                refs=index_references(p["stored_evidence"])
                require(not (ref_ids & refs.keys()),"Evidence reused across cases")
                ref_ids.update(refs)
                raw_path="/api/v1/incident-context/dynamic?run_id="+rid
                observations=[]; before=None
                for _ in range(RUNS_PER_CASE):
                    start=perf_counter_ns()
                    result=call(raw_path)
                    observations.append(perf_counter_ns()-start)
                    twin=context_binding(result,core,refs,initial,modeled=modeled)
                    require(before is None or before==twin,"Twin changed between readbacks")
                    before=twin
                verify_path="/api/v1/component-verification?run_id="+rid
                diagnostic=None
                if modeled:
                    try:
                        call(verify_path)
                    except HTTPError as e:
                        require(e.code==503 and json.load(e)["error"]=="COMPONENT_VERIFY_UNVERIFIED","wrong modeled Verify refusal")
                        refusals+=1
                    else:
                        raise ValueError("modeled quota admitted as a measured verification")
                else:
                    v=call(verify_path)
                    require(v["run_id"]==rid!=sim and v["sim_run_id"]==sim and v["receipt_sha256"]==h
                            and v["source_artifact_id"]==ORIGINAL_ARTIFACT and index_references(v["evidence"])==refs
                            and v["root_cause"]=="UNKNOWN" and v["causality_established"] is False
                            and v["action_authorized"] is False,"foreign diagnostic result")
                    diagnostic={k:v[k] for k in ("sim_run_id","profile","client_symptom","lab_intervention_witness",
                                                "first_verification","final_verification","receipt_sha256")}
                reports.append({"run_id":rid,"incident_id":core["incident_id"],"root":twin["root"],
                                "evidence_count":len(refs),"evidence_sha256":digest(sorted(refs.items())),
                                "potential_applications":[a["node_id"] for a in twin["potential_exposure"]["applications"]],
                                "reported_user_ids":twin["reported_user_ids"],"diagnostic":diagnostic,
                                "modeled_scenario":twin["scenario_bindings"][0] if modeled else None,
                                "readback_median_ms":round(median(observations)/1e6,3)})
            try:
                call("/api/v1/incident-context/dynamic?run_id="+reports[0]["diagnostic"]["sim_run_id"])
            except HTTPError as e:
                require(e.code==503,"foreign simulation Run was not safely rejected")
                refusals+=1
            else:
                raise ValueError("simulator Run passed as Core Run")
        finally:
            gamma.shutdown();thread.join(5)
    require(graph_sha(Graph(get(tp,"/api/twin/graph")))==initial,"Twin topology mutated")
    require(len(core_ids)==4 and len(ref_ids)==31 and refusals==2,"bench inventory mismatch")
    return {"result":"NAS_TWIN_LAB_BENCH_PASS","source_sha":os.getenv("GITHUB_SHA"),"native_archive":ORIGINAL_ARTIFACT,
            "topology_sha256":initial,"relationship":relation,"cases":reports,"stable_readbacks":4*RUNS_PER_CASE,
            "expected_refusals":refusals,"historical_wire_replayed":False,"production_authorized":False,
            "latency_scope":"LOCAL_HTTP_CORE_EVIDENCE_TWIN_READBACK_ONLY_NOT_SLA"}


if __name__=="__main__":
    require(len(sys.argv)==2,"exact NAS CLI archive required")
    print(json.dumps(run(Path(sys.argv[1])),sort_keys=True))
