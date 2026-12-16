"""Same-SHA E32 real-model, Core/Evidence, SQLite ledger and restart campaign.

Advisory only. Never renew a freshness deadline or submit a Worker action.
"""
import argparse
import json
import os
import subprocess
import time
import hashlib
import hmac
import sqlite3
from contextlib import closing, contextmanager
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
from dependency_guarded_publication import GuardedReviewPublisher
from authority_guard_operations_candidate import AdmissionIdentity, lookup_receipt
from authority_restore_guard_candidate import provision_witness, open_existing, snapshot
from collector_admission_fence import initialize, provision
from enterprise_historical_correlation import reconstruct

@contextmanager
def guard_databases(root, sha, repetition, kind, target_id, token, *, create, exclusive_http_thread=False):
    """One explicit disposable authority/witness pair per LAB episode.

    Distinct files on the same hosted runner are not independent disaster
    recovery domains. Readback opens existing files only; never reprovisions.
    The credential is domain-separated and never exported to the report.
    """
    import re
    require(type(repetition) is int and repetition in (1, 2)
            and kind in ROOTS and re.fullmatch("[a-f0-9]{32}", target_id)
            and re.fullmatch("[a-f0-9]{64}", token), "invalid guard episode")
    scope = ("synthetic-demo", ROOTS[kind], "COLLECTOR-e32")
    key = hmac.new(bytes.fromhex(token),
        f"e32-guard-v1:{sha}:{repetition}:{kind}:{target_id}".encode(),
        hashlib.sha256).hexdigest()
    directory = root / f"{repetition}-{kind}"
    authority_path = directory / "authority.db"
    witness_path = directory / "witness.db"
    if create:
        directory.mkdir(mode=0o700, exist_ok=False)
        with closing(sqlite3.connect(authority_path,check_same_thread=not exclusive_http_thread)) as authority, closing(sqlite3.connect(witness_path,check_same_thread=not exclusive_http_thread)) as witness:
            authority_path.chmod(0o600); witness_path.chmod(0o600)
            initialize(authority); provision(authority, scope, key)
            provision_witness(authority, witness)
            yield authority, witness, scope, key
    else:
        require(directory.is_dir() and not directory.is_symlink()
                and authority_path.is_file() and not authority_path.is_symlink()
                and witness_path.is_file() and not witness_path.is_symlink(),
                "guard files unavailable")
        with closing(open_existing(authority_path)) as authority, closing(open_existing(witness_path)) as witness:
            yield authority, witness, scope, key


def guard_proof(authority, witness, scope, key, record, read_context):
    """Reconstruct the exact guarded batch from independently read Evidence."""
    binding = record["binding"]
    run_id = binding["run_id"]
    core, context = read_context(run_id)
    require(context["root"] == scope[1], "guard resource mismatch")
    rows = [reconstruct(item["signal"], context["root"])
            for item in context["verified_signals"]]
    require(len(rows) == 3, "guard corpus mismatch")
    incident, = ingest(rows)["incidents"]
    batch = digest(incident)
    require(core["run"]["incident_id"] == binding["incident_id"] ==
            "INC-CI-INGEST-" + batch[:32], "guard incident mismatch")
    identity = AdmissionIdentity(scope, key, 0, binding["target_id"], batch)
    stored = lookup_receipt(authority, witness, identity)
    require(stored == {"state":"COMMITTED", "run_id":run_id,
                       "receipt_sha256":digest(binding)}, "guard receipt mismatch")
    authority_hash = snapshot(authority)
    require(witness.execute("SELECT state,digest,lease FROM guard WHERE id=1").fetchone()
            == ("READY",authority_hash,None), "guard witness mismatch")
    return {"classification":"SYNTHETIC_E32_GUARDED_PUBLICATION",
            "scope":list(scope), "generation":0, "episode":binding["target_id"],
            "batch_sha256":batch, "authority_sha256":authority_hash,
            "receipt":stored, "witness_state":"READY",
            "independent_restore_domain_attested":False,
            "action_authorized":False,"production_authorized":False,
            "operational_decision":"DENY"}


def check_policy_pair(case,record,ledger,owner,receipt,read_context,guard):
    """Record Policy escalation even if the Analyst stopped before the Critic.

    Caller has checked ownership, Evidence and the persisted review. An escalation
    cannot satisfy the two-model qualification or authorize any intervention.
    """
    binding=record["binding"]
    rid=binding["run_id"]
    calls=record["assessment"]["invocations"]
    pair_valid=len(calls)==2 and all(c["status"]=="VALIDATED" and c["model"]==SPECS[i][0]
            for i,c in enumerate(calls))
    if not pair_valid:
        analyst=record["assessment"]["analyst"]
        critic=record["assessment"]["critic"]
        # Retain only validated receipt metadata, never prompts or model output.
        case["incomplete_pair"]={"review_id":record["review_id"],
            "receipt_sha256":record["receipt_sha256"],
            "state":record["assessment"]["state"],
            "abstained_roles":[role for role,answer in (("ANALYST",analyst),("CRITIC",critic))
                               if answer and answer["verdict"]=="ABSTAIN"],
            "invocations":[
                {k:c[k] for k in ("role","model","prompt_version","status","rejection_code",
                    "latency_ms","retry_count","request_count","total_tokens") if k in c}
                for c in calls]}
        require(record["assessment"]["state"]!="OBSERVATION_SUPPORTED",
                "incomplete validated model pair")
    decision=preflight(ledger,owner,receipt,record["review_id"],rid,read_context,publication_guard=guard)
    expected=("PREFLIGHT_PASSED" if record["assessment"]["state"]=="OBSERVATION_SUPPORTED" else "ESCALATE")
    require(decision["decision"]==expected and decision["max_attempts"]==0
            and decision["action_authorized"] is False and decision["production_authorized"] is False
            and decision["operational_decision"]=="DENY","preflight mismatch or unexpected authority")
    case["policy_preflight"]=decision
    require(pair_valid, "incomplete validated model pair")
    if expected=="PREFLIGHT_PASSED":
        require(decision["binding_sha256"]==binding["binding_sha256"]
                and decision["receipt_sha256"]==record["receipt_sha256"],"preflight evidence mismatch")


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
    guard_root=Path(os.environ["V3_ROOT"])/"e32-guard-lab"
    diagnostic=args.mode=="cache-diagnostic"
    if diagnostic:
        require(os.environ.get("GITHUB_EVENT_NAME")=="push" and
                os.environ.get("GITHUB_REF_NAME")=="qa/v3-e32-first-cache-diagnostic-20261216",
                "isolated first-cache diagnostic only")
    if args.mode=="publish" or diagnostic:
        guard_root.mkdir(mode=0o700,exist_ok=False)
    else:
        require(guard_root.is_dir() and not guard_root.is_symlink(),"guard root unavailable")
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
            with guard_databases(guard_root,sha,case["repetition"],case["incident_type"],case["target_id"],token,create=False) as (authority,witness,scope,key):
                proof=guard_proof(authority,witness,scope,key,restored,read_context)
            require(proof==case["publication_guard"],"guard readback changed")
            cases.append({**case,"record":restored,"publication_guard":proof})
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
    if diagnostic:
        report.update(classification="V3_E32_FIRST_CACHE_DIAGNOSTIC_ONLY",
                      integrated_qualified=False,baseline_failure_run=49106636475)
    save(report)
    for p,spec in zip(ports,SPECS):
        report["model_attestations"].append(attest(p,*spec))
        save(report)
    runs,targets,evidence,reviews=set(),set(),set(),set()
    for repetition in ((1,) if diagnostic else (1,2)):
        for kind in (("CACHE_CONNECTION_FAILURE",) if diagnostic else ROOTS):
            case={"incident_type":kind,"repetition":repetition,"result":"INCOMPLETE"}
            report["cases"].append(case);save(report)
            with DependencyFixture(kind) as target, guard_databases(guard_root,sha,repetition,kind,target.target_id,token,create=True) as (authority,witness,scope,key):
                guard=GuardedReviewPublisher(authority,witness,scope,key,0,graph)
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
                    record=ledger.execute_preaction(owner,receipt,publish,read_context,*providers,publication_guard=guard)
                    binding=record["binding"]
                    rid=binding["run_id"]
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
                    check_policy_pair(case,record,ledger,owner,receipt,read_context,guard)
                    require(target.attempts==0 and target.state=="FAULT","unexpected intervention")
                    case["publication_guard"]=guard_proof(authority,witness,scope,key,record,read_context)
                    runs.add(rid);targets.add(target.target_id);evidence.update(refs);reviews.add(record["review_id"])
                    case.update(record=record,result="VALIDATED_PAIR_PERSISTED")
                except Exception as exc:
                    case.update(result="REJECTED_OR_INCOMPLETE",error=type(exc).__name__+": "+str(exc)[:240])
                case["elapsed_ns_including_observe"]=time.monotonic_ns()-start
                require(target.attempts==0,"unexpected intervention")
                save(report)
    complete=len(reviews)==len(runs)==len(targets)==4 and len(evidence)==12
    report.update(runs=len(runs),evidence=len(evidence),reviews=len(reviews),
                  guarded_publications=sum(c.get("publication_guard",{}).get("receipt",{}).get("state")=="COMMITTED" for c in report["cases"]),
                  policy_preflights_passed=sum(c.get("policy_preflight",{}).get("decision")=="PREFLIGHT_PASSED" for c in report["cases"]),
                  policy_preflights_escalated=sum(c.get("policy_preflight",{}).get("decision")=="ESCALATE" for c in report["cases"]),
                  result="PASS_INTEGRATED_ADVISORY_ONLY" if complete else "INCOMPLETE")
    if diagnostic:
        # Never produce a four-case qualification or an admissible readback input.
        observed=(len(report["cases"])==1 and len(reviews)==len(runs)==len(targets)==1
                  and len(evidence)==3 and report["guarded_publications"]==1
                  and report["cases"][0]["result"]=="VALIDATED_PAIR_PERSISTED")
        report["result"]="CACHE_PAIR_OBSERVED_ONLY" if observed else "INCOMPLETE"
        save(report)
        return observed
    save(report)
    return complete

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=("publish","readback","cache-diagnostic"))
    parser.add_argument("--analyst-port",type=int)
    parser.add_argument("--critic-port",type=int)
    parser.add_argument("--report",required=True)
    parser.add_argument("--prior")
    raise SystemExit(0 if qualify(parser.parse_args()) else 1)
