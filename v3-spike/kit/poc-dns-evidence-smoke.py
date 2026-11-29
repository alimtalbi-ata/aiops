"""Publish measured DNS component observations into real LAB Core/Evidence.
Controller restoration only: no Worker, LLM or autonomous Policy admission.
"""
import json,os,sys,subprocess,time
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from lab_dns_fixture import DNSFixture
from dns_measurement import ROOT,record,assess
from dns_diagnostic import diagnose
from enterprise_context import Graph,digest,normalize
from core_ingest import create_and_persist
from lab_context import get,dynamic_context
from evidence_retrieval import index_references
from runpy import run_path
port=run_path(str(Path(__file__).with_name("poc-expanded-cmdb-smoke.py")))["port"]

def stamp():return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def main():
    assert os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
    assert os.environ.get("V3_ROOT")=="/tmp/aiops-v3-ci"
    token=os.environ["V3_LAB_TOKEN"]
    cp,tp,ep=port("core",810),port("twin",811),port("evidence",812)
    graph=Graph(get(tp,"/api/twin/graph"))
    def publish(rows):
        for row in rows:graph.validate_signal(ROOT,normalize(row["enterprise"],row["kind"]))
        started=time.perf_counter()
        result=create_and_persist(rows,cp,token,ep)
        run=result["core"]["run"]
        core,details=dynamic_context(cp,token,run["run_id"],tp,ep,ROOT,include_signals=True,multiasset=True)
        project=graph.project(details,run)
        assert core["run"]==run and core["production_authorized"] is False
        assert index_references(details["evidence"])==index_references(result["stored_evidence"])
        assert len(details["verified_signals"])==len(rows)
        assert project["causality_established"] is False and project["observed_outage_established"] is False
        return {"run":run,"evidence":details["evidence"],"projection_sha256":digest(project),
                "publication_readback_ms":round((time.perf_counter()-started)*1000,3)},details["verified_signals"]
    episodes=[]
    for restore in (True,False):
        with DNSFixture() as fixture:
            b=record(fixture.target_id,"baseline",fixture.probe(),stamp())
            time.sleep(1.05)
            fixture.inject()
            i=record(fixture.target_id,"incident",fixture.probe(),stamp())
            original,old=publish([b,i])
            core,details=dynamic_context(cp,token,original["run"]["run_id"],tp,ep,ROOT,include_signals=True,multiasset=True)
            diagnostic=diagnose(core,details,graph)
            assert diagnostic["state"]=="CANDIDATE_ONLY" and diagnostic["action_authorized"] is False
            assert diagnostic["candidate"]["target"]==fixture.target_id
            if restore:fixture.restore()
            time.sleep(1.05)
            a=record(fixture.target_id,"recovery",fixture.probe(),stamp())
            comparison,new=publish([a])
            verdict=assess(old+new)
            assert verdict["state"]==("RECOVERED" if restore else "NOT_RECOVERED")
            assert original["run"]["run_id"]!=comparison["run"]["run_id"]
            assert original["run"]["incident_id"]!=comparison["run"]["incident_id"]
            assert not set(index_references(original["evidence"]))&set(index_references(comparison["evidence"]))
            assert fixture.server.requests==15
            episodes.append({"scenario_id":"DNS_FAILURE","original":original,"comparison":comparison,"preaction_diagnostic":diagnostic,
                "measurements":[r["enterprise"]["dns_measurement"] for r in (b,i,a)],"verification":verdict,
                "controller_restorations":int(restore),"worker_executions":0,"ai_invocations":0,
                "autonomous_policy_admissions":0,"production_authorized":False})
    runs=[e[k]["run"]["run_id"] for e in episodes for k in ("original","comparison")]
    refs=[r["evidence_id"] for e in episodes for k in ("original","comparison") for r in e[k]["evidence"]]
    assert len(set(runs))==len(runs)==4 and len(set(refs))==len(refs)==6
    return {"classification":"MEASURED_DNS_COMPONENT_PERSISTENCE","result":"PASS",
            "source_sha":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
            "episodes":episodes,"distinct_runs":4,"distinct_evidence":6,"production_authorized":False}
if __name__=="__main__":print(json.dumps(main(),sort_keys=True))
