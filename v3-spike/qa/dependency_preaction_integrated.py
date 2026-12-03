"""Same-SHA E32 real-model, Core/Evidence, SQLite ledger and restart campaign.

Advisory only. Never renew a freshness deadline or submit a Worker action.
"""
import argparse
import json
import os
import subprocess
import time
from pathlib import Path
from dependency_component_archive import ROOTS, digest, require
from dependency_preaction import PreactionOwner, MAX_AGE_NS
from lab_service_dependency_fixtures import DependencyFixture
from model_attestation import SPECS, attest
from ai_invocation_ledger import InvocationLedger
from core_ingest import create_and_persist, read_ingestion_evidence
from lab_context import get, dynamic_context
from enterprise_context import Graph, normalize
from ingestion_demo import ingest
from evidence_retrieval import index_references
from multidomain_capacity_persistence import port
from recovery_verify import verify_component_archive
from dependency_policy_preflight import preflight

def qualify(args):
    require(os.environ.get("GITHUB_ACTIONS")=="true"
            and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("V3_ROOT")=="/tmp/aiops-v3-ci","disposable hosted LAB required")
    sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    require(sha==os.environ.get("GITHUB_SHA") and MAX_AGE_NS==60_000_000_000,"source or freshness mismatch")
    cp,tp,ep=port("core",810),port("twin",811),port("evidence",812)
    token=os.environ["V3_LAB_TOKEN"]
    graph=Graph(get(tp,"/api/twin/graph"))
    ledger=InvocationLedger(os.environ["V3_ROOT"])
    def read_context(rid):
        return dynamic_context(cp,token,rid,tp,ep,"NODE-CI-ROOT",include_signals=True,multiasset=True)
    path=Path(args.report)
    def save(report):
        temp=path.with_suffix(".tmp")
        temp.write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
        temp.replace(path)
    if args.mode=="readback":
        require(args.prior is not None and args.analyst_port is None and args.critic_port is None,
                "readback must not configure model providers")
        prior=json.loads(Path(args.prior).read_text())
        require(prior["source_sha"]==sha and prior["result"]=="PASS_INTEGRATED_ADVISORY_ONLY"
                and len(prior["cases"])==4,"incomplete or foreign report")
        cases=[]
        for case in prior["cases"]:
            record=case["record"]
            rid=record["binding"]["run_id"]
            restored=ledger.read_preaction(record["review_id"],read_context,rid)
            require(restored==record,"ledger readback changed")
            cases.append({**case,"record":restored})
        result={**prior,"cases":cases}
        require(result==prior,"restart mismatch")
        save(result)
        return True

    ports=(args.analyst_port,args.critic_port)
    require(args.prior is None and all(type(p) is int and 1024<=p<=65535 and p not in (7770,7777,7790)
            for p in ports) and len(set(ports+ (cp,tp,ep)))==5,"invalid endpoints")
    providers=[{"endpoint":f"http://127.0.0.1:{p}/v1/chat/completions","model":spec[0]}
               for p,spec in zip(ports,SPECS)]
    report={"classification":"V3_E32_INTEGRATED_PREACTION_REVIEW","source_sha":sha,
            "result":"INCOMPLETE","freshness_limit_ns":MAX_AGE_NS,"model_attestations":[],
            "cases":[],"worker_executions":0,"policy_action_admissions":0,
            "production_authorized":False,"learn_eligible":False}
    save(report)
    for p,spec in zip(ports,SPECS):
        report["model_attestations"].append(attest(p,*spec))
        save(report)
    runs,targets,evidence,reviews=set(),set(),set(),set()
    for repetition in (1,2):
        for kind in ROOTS:
            case={"incident_type":kind,"repetition":repetition,"result":"INCOMPLETE"}
            report["cases"].append(case);save(report)
            with DependencyFixture(kind) as target:
                owner=PreactionOwner(target)
                target.inject()
                start=time.monotonic_ns()
                receipt=owner.observe()
                case["target_id"]=target.target_id
                case["observation_sha256"]=receipt["observation_sha256"]
                save(report)
                def publish(rows):
                    require(len(rows)==3,"exact three signals required")
                    for row in rows:
                        graph.validate_signal(ROOTS[kind],normalize(row["enterprise"],"event"))
                    published=create_and_persist(rows,cp,token,ep)
                    run=published["core"]["run"]
                    refs=published["stored_evidence"]
                    observed=read_ingestion_evidence(ep,run,ingest(rows)["incidents"][0],refs)
                    require(len(index_references(refs))==3 and index_references(observed)==index_references(refs),
                            "publication Evidence mismatch")
                    case["published_run_id"]=run["run_id"];save(report)
                    return run["run_id"]
                try:
                    record=ledger.execute_preaction(owner,receipt,publish,read_context,*providers)
                    binding=record["binding"]
                    rid=binding["run_id"]
                    calls=record["assessment"]["invocations"]
                    require(len(calls)==2 and all(c["status"]=="VALIDATED" and c["model"]==SPECS[i][0]
                            for i,c in enumerate(calls)), "incomplete validated model pair")
                    require(record["assessment"]["target_id"]==target.target_id
                            and binding["observation_sha256"]==receipt["observation_sha256"]
                            and record["receipt_persisted"] is True
                            and record["operational_decision"]=="DENY"
                            and all(record[k] is False for k in ("live_freshness_attested","action_authorized","production_authorized")),
                            "unexpected review authority")
                    refs=index_references(list(binding["bindings"].values()))
                    require(len(refs)==3 and not evidence.intersection(refs)
                            and rid not in runs and target.target_id not in targets
                            and record["review_id"] not in reviews,"cross-episode identity")
                    try:verify_component_archive(read_context,rid)
                    except ValueError:pass
                    else:raise ValueError("preaction admitted as recovery archive")
                    require(ledger.read_preaction(record["review_id"],read_context,rid)==record,"immediate ledger mismatch")
                    decision=preflight(ledger,owner,receipt,record["review_id"],rid,read_context)
                    case["policy_preflight"]=decision
                    expected=("PREFLIGHT_PASSED" if record["assessment"]["state"]=="OBSERVATION_SUPPORTED" else "ESCALATE")
                    require(decision["decision"]==expected and decision["max_attempts"]==0
                            and decision["action_authorized"] is False and decision["production_authorized"] is False
                            and decision["operational_decision"]=="DENY","preflight mismatch or unexpected authority")
                    if expected=="PREFLIGHT_PASSED":
                        require(decision["binding_sha256"]==binding["binding_sha256"]
                                and decision["receipt_sha256"]==record["receipt_sha256"],"preflight evidence mismatch")
                    require(target.attempts==0 and target.state=="FAULT","unexpected intervention")
                    runs.add(rid);targets.add(target.target_id);evidence.update(refs);reviews.add(record["review_id"])
                    case.update(record=record,result="VALIDATED_PAIR_PERSISTED")
                except Exception as exc:
                    case.update(result="REJECTED_OR_INCOMPLETE",error=type(exc).__name__+": "+str(exc)[:240])
                case["elapsed_ns_including_observe"]=time.monotonic_ns()-start
                require(target.attempts==0,"unexpected intervention")
                save(report)
    complete=len(reviews)==len(runs)==len(targets)==4 and len(evidence)==12
    report.update(runs=len(runs),evidence=len(evidence),reviews=len(reviews),
                  policy_preflights_passed=sum(c.get("policy_preflight",{}).get("decision")=="PREFLIGHT_PASSED" for c in report["cases"]),
                  policy_preflights_escalated=sum(c.get("policy_preflight",{}).get("decision")=="ESCALATE" for c in report["cases"]),
                  result="PASS_INTEGRATED_ADVISORY_ONLY" if complete else "INCOMPLETE")
    save(report)
    return complete

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=("publish","readback"))
    parser.add_argument("--analyst-port",type=int)
    parser.add_argument("--critic-port",type=int)
    parser.add_argument("--report",required=True)
    parser.add_argument("--prior")
    raise SystemExit(0 if qualify(parser.parse_args()) else 1)
