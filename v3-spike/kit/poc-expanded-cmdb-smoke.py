"""Actual CI service persistence for modeled incidents, never real recovery."""
import json,os,re,subprocess,sys,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from enterprise_context import Graph,digest,normalize
import enterprise_catalog_v2 as v2
import enterprise_datacenter_scenarios as v3
from core_ingest import create_and_persist,read_ingestion_evidence
from core_read import read_run
from ingestion_demo import ingest
from lab_context import get,dynamic_context
from evidence_retrieval import index_references
from http_demo import server
from enterprise_historical_correlation import historical_preview
from historical_analyst_critic import assess

def port(service,n):
    value=subprocess.check_output(["docker","compose","-f","v3-spike/kit/compose.poc-source.yml","port",service,str(n)],text=True).strip()
    if not re.fullmatch(r"127\.0\.0\.1:[0-9]{4,5}",value):raise ValueError("non-loopback binding")
    return int(value.rsplit(":",1)[1])

def run(prior,*,datacenter=False):
    profile=v3 if datacenter else v2
    describe,batch,SCENARIOS=profile.describe,profile.batch,profile.SCENARIOS
    expected_nodes,expected_edges=(57,100) if datacenter else (46,78)
    expected_runs=len(SCENARIOS)
    assert os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
    assert os.environ.get("V3_ROOT")=="/tmp/aiops-v3-ci"
    sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    token=os.environ["V3_LAB_TOKEN"]
    cp,tp,ep=port("core",810),port("twin",811),port("evidence",812)
    graph=Graph(get(tp,"/api/twin/graph"))
    assert len(graph.nodes)==expected_nodes and len(graph.edges)==expected_edges
    catalog=describe(graph)
    route="/api/v1/enterprise-datacenter-catalog" if datacenter else "/api/v1/enterprise-expanded-catalog"
    with server(context_config=(tp,ep,"NODE-CI-ROOT","INC-CI-CONTEXT")) as gamma:
        thread=threading.Thread(target=gamma.serve_forever,daemon=True);thread.start()
        try:assert get(gamma.server_port,route)==catalog
        finally:gamma.shutdown();thread.join(5)
    results=[];runs=set();evidence=set();incidents=set()
    campaign_at="2026-01-01T09:00:00Z"
    batches={}
    for i,definition in enumerate(SCENARIOS,1):
        ident=definition[0]
        rows=batch(ident,1,campaign_at)
        batches[ident]=rows
        for row in rows:graph.validate_signal(row["resource"],normalize(row["enterprise"],row["kind"]))
        started=time.perf_counter()
        if prior is None:
            result=create_and_persist(rows,cp,token,ep)
            run=result["core"]["run"];refs=result["stored_evidence"]
        else:
            saved=prior["scenarios"][i-1]
            assert saved["scenario_id"]==ident
            run=read_run(cp,token,saved["run_id"])["run"];refs=saved["evidence"]
        corr=ingest(rows)["incidents"][0]
        observed=read_ingestion_evidence(ep,run,corr,refs)
        core,details=dynamic_context(cp,token,run["run_id"],tp,ep,rows[0]["resource"],include_signals=True,multiasset=True)
        project=graph.project(details,run)
        idx=index_references(refs)
        assert core["run"]==run and index_references(observed)==index_references(details["evidence"])==idx
        assert len(refs)==4 and run["mode"]=="DEMO" and core["production_authorized"] is False
        assert not project["observed_outage_established"] and not project["causality_established"]
        assert len(project["timeline"])==4 and all(e["scenario"]["scenario_id"]==ident for e in project["timeline"])
        bindings=project["scenario_bindings"]
        assert len(bindings)==1 and bindings[0]["state"]=="COMPLETE_MODELED_WINDOW"
        binding=bindings[0]
        assert binding["scenario_id"]==ident and binding["run_id"]==run["run_id"] and binding["incident_id"]==run["incident_id"]
        assert index_references(binding["phases"])==idx and binding["measurement_performed"] is False
        assert binding["action_authorized"] is False and binding["worker_submission"] is None
        if datacenter:assert binding["related_incident_type"]==ident
        assert run["run_id"] not in runs and run["incident_id"] not in incidents and not evidence.intersection(idx)
        runs.add(run["run_id"]);incidents.add(run["incident_id"]);evidence.update(idx)
        result={"scenario_id":ident,"asset_id":rows[0]["resource"],"run_id":run["run_id"],"incident_id":run["incident_id"],
                "evidence":[idx[k] for k in sorted(idx)],"projection_sha256":digest(project),"batch_sha256":digest(rows),
                "signals":4,"modeled_baseline":definition[5],"modeled_incident":definition[6],"unit":definition[4],
                "publication_readback_ms":round((time.perf_counter()-started)*1000,3) if prior is None else saved["publication_readback_ms"],
                "classification":"MODEL_GENERATED_PERSISTED","qualification":"PASS_MODELED_PERSISTENCE",
                "actual_recovery":"N/M","action_executed":False,"production_authorized":False}
        if datacenter:result["binding_sha256"]=binding["binding_sha256"]
        if prior is not None:assert result==saved
        results.append(result)
    assert len(runs)==len(incidents)==expected_runs and len(evidence)==4*expected_runs
    by_run={row["run_id"]:row for row in results}
    # Re-deliver every scenario after the entire campaign has been persisted.
    # This exercises the actual Core/Evidence/Policy publication path; the
    # readback phase after restart remains strictly read-only.
    if prior is None:
        for saved in reversed(results):
            rows=batches[saved["scenario_id"]]
            replay=create_and_persist(list(reversed(rows))+[rows[0]],cp,token,ep)
            assert replay["core"]["run"]["run_id"]==saved["run_id"]
            assert replay["core"]["run"]["incident_id"]==saved["incident_id"]
            assert index_references(replay["stored_evidence"])==index_references(saved["evidence"])
    else:
        assert prior["idempotent_replays"]==len(results)

    def load(rid):
        return dynamic_context(cp,token,rid,tp,ep,by_run[rid]["asset_id"],
                               include_signals=True,multiasset=True)

    # Reuse the production historical-correlation bound (2–5 Runs).
    # All sixteen cases participate; no claim of a single unbounded RCA.
    history_reports=[]
    for offset in range(0,len(results),4):
        ids=[r["run_id"] for r in results[offset:offset+4]]
        h=historical_preview(ids,120,graph,load)
        assert h==historical_preview(list(reversed(ids)),120,graph,load)
        expected={r["evidence_id"]:(rid,by_run[rid]["incident_id"],r["payload_hash"])
                  for rid in ids for r in by_run[rid]["evidence"]}
        refs=[ref for group in h["groups"] for signal in group["signals"]
              for ref in signal["evidence_refs"]]
        actual={r["evidence_id"]:(r["run_id"],r["incident_id"],r["payload_hash"]) for r in refs}
        assert len(refs)==len(actual)==len(expected)==4*len(ids)
        assert actual==expected and h["verified_evidence_count"]==4*len(ids) and h["unique"]==4*len(ids)
        assert not h["causality_established"] and not h["incidents_created"] and not h["undated"]
        a=assess(h)
        assert a["analyst"]["root_cause"]=="UNKNOWN" and a["analyst"]["llm_inference_performed"] is False
        assert a["critic"]["projection_matches"] is True and a["operational_decision"]=="DENY"
        history_reports.append({"run_ids":h["run_ids"],"verified_evidence_count":len(actual),
                                "candidate_count":h["candidate_count"],"history_sha256":digest(h),
                                "assessment_sha256":digest(a),"state":a["analyst"]["state"]})
    if not datacenter:assert sum(r["candidate_count"] for r in history_reports)>0
    report={"classification":"V3_DATACENTER_CMDB_PERSISTENCE" if datacenter else "V3_EXPANDED_CMDB_PERSISTENCE",
            "source_sha":sha,"result":"PASS","nodes":expected_nodes,"edges":expected_edges,
            "asset_types":len({n["type"] for n in graph.nodes.values()}),"catalog_sha256":catalog["catalog_sha256"],
            "distinct_runs":len(runs),"distinct_evidence":len(evidence),"worker_executions":0,
            "campaign_at":campaign_at,"idempotent_replays":len(results),
            "historical_windows":history_reports,"real_ai":"NOT_RUN","independent_verify":"NOT_RUN",
            "scenarios":results,"production_authorized":False,"operational_decision":"DENY"}
    if datacenter:
        # Read the same persisted Run through GAMMA, using its canonical root resolution.
        with server(core_config=(cp,token,"unused"),context_config=(tp,ep,"NODE-CI-ROOT","INC-CI-CONTEXT")) as gamma:
            thread=threading.Thread(target=gamma.serve_forever,daemon=True);thread.start()
            try:
                for saved in results:
                    context=get(gamma.server_port,"/api/v1/enterprise-context?run_id="+saved["run_id"])
                    assert context["run_id"]==saved["run_id"] and context["incident_id"]==saved["incident_id"]
                    assert context["root"]==saved["asset_id"] and context["operational_decision"]=="DENY"
                    assert len(context["scenario_bindings"])==1 and context["scenario_bindings"][0]["binding_sha256"]==saved["binding_sha256"]
            finally:gamma.shutdown();thread.join(5)
        report["gamma_context_readbacks"]=len(results)
    if prior is not None:assert report==prior
    return report

if __name__=="__main__":
    if sys.argv[1:] not in (["publish"],["readback"],["publish","datacenter"],["readback","datacenter"]):
        raise ValueError("invalid bounded campaign")
    print(json.dumps(run(json.load(sys.stdin) if sys.argv[1]=="readback" else None,datacenter=sys.argv[2:]==["datacenter"]),sort_keys=True))
