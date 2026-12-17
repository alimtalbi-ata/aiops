"""Persist bounded component receipts as explicitly labeled LAB proxy events.
No physical saturation, recovery by Worker, causal RCA or tenant ACL claim.
"""
import itertools
import json
import os
import re
import subprocess
import sys
import threading
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from datetime import datetime
from enterprise_context import Graph, P, digest, normalize
from lab_context import get, dynamic_context
from core_ingest import read_ingestion_evidence
from ingestion_demo import ingest
from evidence_retrieval import index_references
from http_demo import server
from enterprise_clock import EnterpriseClock
from multidomain_capacity_campaign import FIXTURES, validate

ROOTS = {"CPU_SATURATION":P+"LINUX-PAR",
         "DISK_CAPACITY":P+"STORAGE-PAR",
         "DB_CONNECTION_SATURATION":P+"DB-PAY"}

def batches(report, stamp, graph):
    datetime.strptime(stamp,"%Y-%m-%dT%H:%M:%SZ")
    assert report["classification"]=="V3_MULTIDOMAIN_COMPONENT_CAMPAIGN"
    assert report["result"]=="PASS_COMPONENT_ONLY" and report["production_authorized"] is False
    assert (report["patterns"],report["component_runs"],report["recovered"],report["not_recovered"])==(8,24,12,12)
    assert len(report["scenarios"])==8
    namespace=digest(report)
    output=[]
    for i,(expected,scenario) in enumerate(zip(itertools.product((False,True),repeat=3),report["scenarios"])):
        assert scenario["pattern"]==list(expected) and len(scenario["components"])==3
        for (kind,classification,_),restore,component in zip(FIXTURES,expected,scenario["components"]):
            receipt=component["receipt"]
            verdict=validate(kind,classification,restore,receipt)
            assert component["incident_type"]==kind and component["expected_recovery"] is restore and component["verdict"]==verdict
            resource=ROOTS[kind]
            rows=[]
            for ordinal,phase in enumerate(("baseline","incident","after")):
                # The timestamp is the archival observation time, not an
                # invented timestamp for each individual probe.
                message=json.dumps({"classification":classification,"phase":phase,
                    "incident_type":kind,"probe":receipt[phase],"receipt_sha256":digest(receipt)},
                    sort_keys=True,separators=(",",":"))
                assert len(message)<=256
                scope={"asset_id":resource,"occurred_at":stamp,"message":message}
                graph.validate_signal(resource,normalize(scope,"event"))
                rows.append({"id":f"capacity-{namespace[:20]}-{i}-{kind.lower()}-{ordinal}",
                    "kind":"event","source":"lab-component-archive","resource":resource,
                    "tenant":"synthetic-demo","synthetic":True,"severity":"critical" if phase=="incident" else "warning",
                    "enterprise":scope})
            output.append((i,kind,verdict,rows))
    assert len(output)==24
    return output

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def port(name,number):
    args=["docker","compose","-f","v3-spike/kit/compose.poc-source.yml"]
    override=os.environ.get("CAPACITY_COMPOSE_OVERRIDE")
    if override:
        args+=["-f","v3-spike/kit/compose.capacity-lab.yml","-f",override]
    value=subprocess.check_output(args+["port",name,str(number)],text=True).strip()
    if not re.fullmatch(r"127\.0\.0\.1:[0-9]{4,5}",value):
        raise ValueError("loopback LAB required")
    return int(value.rsplit(":",1)[1])

def qualify(report,stamp,prior=None):
    assert os.environ["GITHUB_ACTIONS"]=="true" and os.environ["RUNNER_ENVIRONMENT"]=="github-hosted"
    assert os.environ["V3_ROOT"]=="/tmp/aiops-v3-ci"
    sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    assert report["source_sha"]==sha==os.environ["GITHUB_SHA"]
    cp,tp,ep=port("core",810),port("twin",811),port("evidence",812)
    token=os.environ["V3_LAB_TOKEN"]
    graph=Graph(get(tp,"/api/twin/graph"))
    plan=batches(report,stamp,graph) # prevalidate all before publishing anything
    results=[]; seen_runs=set(); seen_evidence=set(); history_windows=[]
    with server(core_config=(cp,token,"RUN-CI-CONTEXT"),
                context_config=(tp,ep,"NODE-CI-ROOT","INC-CI-CONTEXT"),policy_port=port("policy",813),
                enterprise_clock=EnterpriseClock(os.environ["V3_ROOT"])) as gamma:
        thread=threading.Thread(target=gamma.serve_forever,daemon=True);thread.start()
        origin=f"http://127.0.0.1:{gamma.server_port}"
        opener=build_opener(ProxyHandler({}),NoRedirect())
        def call(path,rows=None):
            req=Request(origin+path,data=None if rows is None else json.dumps(rows).encode(),
                        headers={"Origin":origin,"Content-Type":"application/json"})
            with opener.open(req,timeout=30) as response:
                return json.load(response)
        try:
            for j,(pattern,kind,verdict,rows) in enumerate(plan):
                if prior is None:
                    result=call("/api/v1/ingest/create",rows)
                    run=result["core"]["run"]; refs=result["stored_evidence"]
                    replay=call("/api/v1/ingest/create",list(reversed(rows))+[rows[0]])
                    assert replay["core"]["run"]==run and index_references(replay["stored_evidence"])==index_references(refs)
                else:
                    saved=prior["incidents"][j]
                    run=dynamic_context(cp,token,saved["run_id"],tp,ep,ROOTS[kind],multiasset=True)[0]["run"]
                    refs=saved["evidence"]
                rid=run["run_id"];iid=run["incident_id"]
                assert run["mode"]=="DEMO" and rid not in seen_runs
                corr=ingest(rows)["incidents"][0]
                observed=read_ingestion_evidence(ep,run,corr,refs)
                idx=index_references(refs)
                assert len(idx)==3 and index_references(observed)==idx and not seen_evidence.intersection(idx)
                project=call("/api/v1/enterprise-context?run_id="+rid)
                assert project["run_id"]==rid and project["incident_id"]==iid and project["root"]==ROOTS[kind]
                assert project["production_authorized"] is False and project["operational_decision"]=="DENY"
                assert not project["causality_established"] and not project["observed_outage_established"]
                assert {r["event_id"]:r["message"] for r in project["timeline"]}=={r["id"]:r["enterprise"]["message"] for r in rows}
                assert all(not {"telemetry","observation","measurement","scenario"}.intersection(r) for r in project["timeline"])
                verified=call("/api/v1/component-verification?run_id="+rid)
                assert verified["run_id"]==rid and verified["incident_id"]==iid and verified["incident_type"]==kind
                assert verified["component_verdict"]==verdict and index_references(verified["evidence"])==idx
                assert verified["worker_action_verified"] is False and verified["learn_eligible"] is False
                assert verified["fresh_post_action_observation"] is False and verified["operational_decision"]=="DENY"
                seen_runs.add(rid);seen_evidence.update(idx)
                results.append({"pattern":pattern,"incident_type":kind,"component_verdict":verdict,
                                "run_id":rid,"incident_id":iid,"evidence":[idx[k] for k in sorted(idx)],
                                "context_sha256":digest(project),"component_verify":verified})
            # Compare mixed component outcomes within each common archive window.
            # A shared archive timestamp is not evidence of physical simultaneity.
            for pattern in range(8):
                selected=[r for r in results if r["pattern"]==pattern]
                assert len(selected)==3 and len({r["incident_type"] for r in selected})==3
                ids=[r["run_id"] for r in selected]
                request={"run_ids":ids,"window_seconds":120}
                history=call("/api/v1/enterprise-correlation/historical",request)
                assert history==call("/api/v1/enterprise-correlation/historical",{"run_ids":list(reversed(ids)),"window_seconds":120})
                expected={e["evidence_id"]:(r["run_id"],r["incident_id"],e["payload_hash"])
                          for r in selected for e in r["evidence"]}
                refs=[ref for group in history["groups"] for signal in group["signals"] for ref in signal["evidence_refs"]]
                actual={r["evidence_id"]:(r["run_id"],r["incident_id"],r["payload_hash"]) for r in refs}
                assert len(refs)==len(actual)==len(expected)==9 and actual==expected
                assert history["verified_evidence_count"]==9 and history["unique"]==9
                assert not history["undated"] and not history["causality_established"] and not history["incidents_created"]
                analysis=call("/api/v1/enterprise-correlation/assessment",request)
                assert analysis["analyst"]["correlation_sha256"]==digest(history)
                assert analysis["analyst"]["root_cause"]=="UNKNOWN" and analysis["analyst"]["llm_inference_performed"] is False
                assert analysis["critic"]["projection_matches"] is True and analysis["operational_decision"]=="DENY"
                rag=call("/api/v1/enterprise-correlation/rag-context",request)
                # The archive is not bound to a logical clock publication.
                # Never substitute a current runbook for historical provenance.
                assert rag["correlation_sha256"]==digest(history) and rag["state"]=="NO_REFERENCES"
                assert rag["reference_count"]==0 and rag["llm_inference_performed"] is False
                assert len(rag["runs"])==3 and {r["run_id"] for r in rag["runs"]}==set(ids)
                assert all(r["state"]=="UNBOUND_LEGACY" and r["logical_tick"] is None and not r["references"] for r in rag["runs"])
                assert rag["production_authorized"] is False and rag["operational_decision"]=="DENY"
                history_windows.append({"pattern":pattern,"run_ids":sorted(ids),"evidence_count":len(actual),
                    "candidate_count":history["candidate_count"],"history_sha256":digest(history),
                    "assessment_sha256":digest(analysis),"rag_sha256":digest(rag),
                    "root_cause":"UNKNOWN","rag_state":rag["state"]})
        finally:
            gamma.shutdown();thread.join(5)
    assert len(seen_runs)==24 and len(seen_evidence)==72
    result={"classification":"V3_COMPONENT_ARCHIVE_PRODUCT_PERSISTENCE","source_sha":sha,
            "result":"PASS_ARCHIVE_ONLY","archive_stamp":stamp,"component_report_sha256":digest(report),
            "runs":len(seen_runs),"evidence":len(seen_evidence),"incidents":results,
            "historical_windows":history_windows,"rule_based_assessment":"PASS_ABSTENTION",
            "rag_reference_binding":"UNBOUND_LEGACY_NO_REFERENCES",
            "real_ai":"NOT_RUN","worker":"NOT_RUN","verify":"NOT_RUN","learn":"NOT_RUN",
            "production_authorized":False}
    if prior is not None:assert result==prior
    return result

if __name__=="__main__":
    assert len(sys.argv)==4 and sys.argv[1] in ("publish","readback")
    with open(sys.argv[2]) as source:report=json.load(source)
    if sys.argv[1]=="publish":
        prior=None;stamp=sys.argv[3]
    else:
        with open(sys.argv[3]) as source:prior=json.load(source)
        stamp=prior["archive_stamp"]
    print(json.dumps(qualify(report,stamp,prior),sort_keys=True))
