"""Publish measured DNS component observations into real LAB Core/Evidence.
Controller restoration only: no Worker, LLM or autonomous Policy admission.
"""
import json,os,sys,subprocess,time,threading,http.client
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

def readback(report):
    """No fixture or mutation: compare canonical service reads through GAMMA."""
    from http_demo import server
    sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    if (report["source_sha"]!=sha or report["result"]!="PASS" or len(report["episodes"])!=2
        or report["production_authorized"] is not False):
        raise ValueError("foreign DNS report")
    cp,tp,ep=port("core",810),port("twin",811),port("evidence",812)
    token=os.environ["V3_LAB_TOKEN"]
    comparisons=[]
    with server(core_config=(cp,token,"unused"),context_config=(tp,ep,ROOT,"INC-CI-CONTEXT")) as gamma:
        thread=threading.Thread(target=gamma.serve_forever,daemon=True);thread.start()
        def fetch(original,comparison,expected=200):
            conn=http.client.HTTPConnection("127.0.0.1",gamma.server_port,timeout=10)
            try:
                conn.request("GET","/api/v1/dns/recovery?original_run_id="+original+"&comparison_run_id="+comparison)
                response=conn.getresponse();raw=response.read(65537)
                if response.status!=expected or len(raw)>65536:raise ValueError("unexpected comparison response")
                return json.loads(raw)
            finally:conn.close()
        try:
            for e in report["episodes"]:
                o,a=e["original"],e["comparison"]
                rid,cid=o["run"]["run_id"],a["run"]["run_id"]
                v=fetch(rid,cid)
                assert v["state"]==e["verification"]["state"]
                assert v["original_incident_id"]==o["run"]["incident_id"] and v["comparison_incident_id"]==a["run"]["incident_id"]
                assert index_references(v["original_evidence"])==index_references(o["evidence"])
                assert index_references(v["comparison_evidence"])==index_references(a["evidence"])
                assert v["target_id"]==e["verification"]["target"]
                assert v["windows"]=={m["phase"]:m["window"] for m in e["measurements"]}
                assert v["comparison_sha256"]==digest({k:x for k,x in v.items() if k!="comparison_sha256"})
                assert v["action_receipt_verified"] is False and v["worker_execution_attested"] is False and v["production_authorized"] is False
                for other in (rid,report["episodes"][1-len(comparisons)]["comparison"]["run"]["run_id"]):
                    assert fetch(rid,other,503)["error"]=="DNS_COMPARISON_UNVERIFIED"
                assert fetch(cid,rid,503)["error"]=="DNS_COMPARISON_UNVERIFIED"
                comparisons.append(v)
        finally:gamma.shutdown();thread.join(5)
    result={"classification":"V3_DNS_COMPONENT_GAMMA_READBACK","source_sha":sha,"result":"PASS",
            "comparisons":comparisons,"rejected_pairs":6,"worker_executions":0,"production_authorized":False}
    return result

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
if __name__=="__main__":
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted" or os.environ.get("V3_ROOT")!="/tmp/aiops-v3-ci":
        raise ValueError("disposable CI required")
    if sys.argv[1:]==[]:result=main()
    elif sys.argv[1:]==["readback"]:result=readback(json.load(sys.stdin))
    else:raise ValueError("invalid DNS campaign mode")
    print(json.dumps(result,sort_keys=True))
