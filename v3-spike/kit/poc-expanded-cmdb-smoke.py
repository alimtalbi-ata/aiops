"""Actual CI service persistence for modeled incidents, never real recovery."""
import json,os,re,subprocess,sys,threading,time
from pathlib import Path
from datetime import datetime,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from enterprise_context import Graph,digest,normalize
from enterprise_catalog_v2 import describe,batch,SCENARIOS
from core_ingest import create_and_persist,read_ingestion_evidence
from core_read import read_run
from ingestion_demo import ingest
from lab_context import get,dynamic_context
from evidence_retrieval import index_references
from http_demo import server

def port(service,n):
    value=subprocess.check_output(["docker","compose","-f","v3-spike/kit/compose.poc-source.yml","port",service,str(n)],text=True).strip()
    if not re.fullmatch(r"127\.0\.0\.1:[0-9]{4,5}",value):raise ValueError("non-loopback binding")
    return int(value.rsplit(":",1)[1])

def run(prior):
    assert os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
    assert os.environ.get("V3_ROOT")=="/tmp/aiops-v3-ci"
    sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    token=os.environ["V3_LAB_TOKEN"]
    cp,tp,ep=port("core",810),port("twin",811),port("evidence",812)
    graph=Graph(get(tp,"/api/twin/graph"))
    assert len(graph.nodes)==46 and len(graph.edges)==78
    catalog=describe(graph)
    with server(context_config=(tp,ep,"NODE-CI-ROOT","INC-CI-CONTEXT")) as gamma:
        thread=threading.Thread(target=gamma.serve_forever,daemon=True);thread.start()
        try:assert get(gamma.server_port,"/api/v1/enterprise-expanded-catalog")==catalog
        finally:gamma.shutdown();thread.join(5)
    results=[];runs=set();evidence=set();incidents=set()
    for i,definition in enumerate(SCENARIOS,1):
        ident=definition[0]
        at=(datetime(2026,1,1,9,0)+timedelta(minutes=i)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows=batch(ident,i,at)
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
        assert run["run_id"] not in runs and run["incident_id"] not in incidents and not evidence.intersection(idx)
        runs.add(run["run_id"]);incidents.add(run["incident_id"]);evidence.update(idx)
        result={"scenario_id":ident,"asset_id":rows[0]["resource"],"run_id":run["run_id"],"incident_id":run["incident_id"],
                "evidence":[idx[k] for k in sorted(idx)],"projection_sha256":digest(project),"batch_sha256":digest(rows),
                "signals":4,"modeled_baseline":definition[5],"modeled_incident":definition[6],"unit":definition[4],
                "publication_readback_ms":round((time.perf_counter()-started)*1000,3) if prior is None else saved["publication_readback_ms"],
                "classification":"MODEL_GENERATED_PERSISTED","qualification":"PASS_MODELED_PERSISTENCE",
                "actual_recovery":"N/M","action_executed":False,"production_authorized":False}
        if prior is not None:assert result==saved
        results.append(result)
    assert len(runs)==len(incidents)==16 and len(evidence)==64
    report={"classification":"V3_EXPANDED_CMDB_PERSISTENCE","source_sha":sha,"result":"PASS","nodes":46,"edges":78,
            "asset_types":len({n["type"] for n in graph.nodes.values()}),"catalog_sha256":catalog["catalog_sha256"],
            "distinct_runs":len(runs),"distinct_evidence":len(evidence),"worker_executions":0,
            "scenarios":results,"production_authorized":False,"operational_decision":"DENY"}
    if prior is not None:assert report==prior
    return report

if __name__=="__main__":
    assert sys.argv[1:] in (["publish"],["readback"])
    print(json.dumps(run(json.load(sys.stdin) if sys.argv[1]=="readback" else None),sort_keys=True))
