"""Read-only E17 verification adapter for the future confined Temporal action.

Both readers MUST be server-owned: read_context calls dynamic_context with
include_signals=True; read_action_receipt resolves an authenticated persisted
Worker result, never a request body. A hash is an integrity check, not an
authorization. This module neither measures nor acts/publishes; the independent
collector must publish fresh measured samples using existing ingestion.
"""
import hashlib
import json
import re
from copy import deepcopy
from datetime import datetime
from statistics import median

from evidence_retrieval import index_references
from rca_preview import preview


def digest(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def stamp(value):
    parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    if parsed.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise ValueError("noncanonical timestamp")
    return parsed


def _snapshot(read_context, run_id, refs, scope):
    if not isinstance(run_id, str) or not re.fullmatch(r"RUN-[A-F0-9]{16}", run_id):
        raise ValueError("invalid run")
    core, context = deepcopy(read_context(run_id))
    run = core["run"]
    expected = index_references(refs)
    if (run["run_id"] != run_id or run["mode"] != "DEMO"
        or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", run["incident_id"])
        or core.get("production_authorized") is not False
        or context.get("run_id") != run_id
        or context.get("classification") != "SYNTHETIC_LAB_CONTEXT"
        or context.get("production_authorized") is not False
        or context.get("policy") != "DENY" or context.get("root") != scope[0]
        or index_references(context["evidence"]) != expected):
        raise ValueError("unverified run or evidence binding")
    rows = context["verified_signals"]
    if index_references(rows) != expected:
        raise ValueError("incomplete signal projection")
    signals = {}
    for row in rows:
        sig = row["signal"]
        ent = sig["enterprise"]
        event_id = sig.get("event_id")
        # The persisted correlation projection contains event_id/source/sha256,
        # not raw tenant/resource/id. The trusted dynamic_context reader checks
        # the enclosing synthetic provenance, run, incident, resource and hash.
        if (set(sig) - {"event_id", "source", "sha256", "enterprise", "observation"}
            or not isinstance(event_id, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", event_id)
            or not isinstance(sig.get("source"), str)
            or not re.fullmatch(r"(metric|log|event):[^:]+", sig["source"])
            or not isinstance(sig.get("sha256"), str) or not re.fullmatch(r"[a-f0-9]{64}", sig["sha256"])
            or [ent["asset_id"], ent.get("application_id")] != scope[1:]
            or event_id in signals):
            raise ValueError("invalid normalized signal or duplicate scope")
        signals[event_id] = row
        stamp(ent["occurred_at"])
    return run, signals


def verify_recovery(*, read_context, read_action_receipt, original_run_id,
                    comparison_run_id, scope, original_refs, comparison_refs,
                    action_receipt_id, action_receipt_sha256, autonomous=False):
    """Return measured outcome, never an action permission or causal verdict.

    Proposed C/B receipt contract: SYNTHETIC_LAB_ACTION_RECEIPT with status
    SIMULATED, receipt_id, binding (same as HITL reservation), completed_at
    canonical UTC seconds, operational DENY, host/production flags False.
    The existing E17 harness must be adapted by C; legacy client hash does not
    qualify. The comparison event message binds the trusted receipt digest.
    """
    if (original_run_id == comparison_run_id or not isinstance(scope, list)
        or len(scope) != 3 or not all(isinstance(s, str) and
                                      re.fullmatch(r"NODE-CI-[A-Z0-9-]{1,80}", s) for s in scope)):
        raise ValueError("distinct runs and lab scope required")
    # Detach caller-owned inputs before invoking any reader callback.
    scope = list(scope)
    original_refs = list(index_references(original_refs).values())
    comparison_refs = list(index_references(comparison_refs).values())
    before, old = _snapshot(read_context, original_run_id, original_refs, scope)
    after, new = _snapshot(read_context, comparison_run_id, comparison_refs, scope)
    if before["incident_id"] == after["incident_id"]:
        raise ValueError("comparison must be a new incident/run")
    if any(k not in new or new[k]["signal"] != row["signal"] for k, row in old.items()):
        raise ValueError("original observations changed or missing")
    added = [row for k, row in new.items() if k not in old]
    if len(added) != 2 or set(index_references(original_refs)) & set(index_references(comparison_refs)):
        raise ValueError("fresh comparison evidence required")
    if (not isinstance(action_receipt_id, str)
        or not re.fullmatch(r"ACT-[a-f0-9]{32}", action_receipt_id)
        or not isinstance(action_receipt_sha256, str)
        or not re.fullmatch(r"[a-f0-9]{64}", action_receipt_sha256)):
        raise ValueError("invalid receipt reference")
    receipt = deepcopy(read_action_receipt(action_receipt_id))
    binding = receipt["binding"]
    action = binding["lab_action"]
    refs = index_references(original_refs)
    context_hash = digest([before["incident_id"], original_run_id,
                           [refs[k] for k in sorted(refs)]])
    if type(autonomous) is not bool:raise ValueError("invalid verification mode")
    if autonomous:
        from worker.v3_autonomous_contract import validate_result,FIELDS
        validate_result(receipt,{**before,"scenario_id":"CI-INGEST"},{k:receipt[k] for k in FIELDS})
    if (digest(receipt) != action_receipt_sha256
        or receipt.get("receipt_id") != action_receipt_id
        or receipt.get("classification") != ("SYNTHETIC_LAB_AUTONOMOUS_ACTION_RECEIPT" if autonomous else "SYNTHETIC_LAB_ACTION_RECEIPT")
        or receipt.get("status") != "SIMULATED"
        or receipt.get("executed_on_host") is not False
        or receipt.get("production_authorized") is not False
        or receipt.get("operational_decision") != "DENY"
        or binding.get("run_id") != original_run_id
        or binding.get("workflow_id") != original_run_id
        or binding.get("incident_id") != before["incident_id"]
        or binding.get("context_sha256") != context_hash
        or action.get("action") != "RESET_LAB_HTTP_DELAY"
        or action.get("resource") != scope[0]
        or not re.fullmatch(r"[a-f0-9]{32}", action.get("target_id", ""))
        or (not autonomous and (not re.fullmatch(r"HITL-[a-f0-9]{32}", binding.get("receipt_id", ""))
        or not re.fullmatch(r"[a-f0-9]{64}", binding.get("receipt_sha256", ""))))):
        raise ValueError("unverified action receipt")
    completed = datetime.fromisoformat(receipt["completed_at"]).replace(tzinfo=None,microsecond=0) if autonomous else stamp(receipt["completed_at"])
    observations = []
    action_events = []
    for row in new.values():
        signal = row["signal"]
        ent = signal["enterprise"]
        obs = signal.get("observation")
        if obs is not None:
            measurement = ent["measurement"]
            samples = measurement["samples_ms"]
            if (measurement["classification"] != "MEASURED_SYNTHETIC_LAB"
                or measurement["method"] != "HTTP_MONOTONIC_MEDIAN_5"
                or len(samples) != 5 or obs["value"] != round(median(samples), 3)):
                raise ValueError("invalid measured samples")
            if (obs["phase"] == "recovery") != (signal["event_id"] not in old):
                raise ValueError("recovery must be new evidence")
            observations.append(dict(obs, synthetic=True, evidence_id=row["evidence_id"],
                                     measurement_scope=scope, occurred_at=ent["occurred_at"]))
        elif signal["event_id"] not in old:
            action_events.append(signal)
    if len(observations) != 3 or len(action_events) != 1:
        raise ValueError("expected three measured phases and one new action event")
    event = action_events[0]
    times = {row["phase"]: stamp(row["occurred_at"]) for row in observations}
    if (not event["source"].startswith("event:")
        or event["enterprise"].get("message") !=
            "Temporal lab action receipt " + action_receipt_sha256 + "; original run " + original_run_id
        or not times["incident"] < completed <= stamp(event["enterprise"]["occurred_at"]) < times["recovery"]):
        raise ValueError("unbound or out-of-order action and recovery")
    comparison = preview(observations)["recovery"]
    # Re-read both projections and the persisted receipt. Detached snapshots
    # prevent a mutable reader cache from rewriting our comparison baseline.
    # This detects observed changes; it is not an atomic multi-store snapshot.
    final_run, final_old = _snapshot(read_context, original_run_id, original_refs, scope)
    if final_run != before or final_old != old:
        raise ValueError("original run changed during verification")
    final_comparison, final_new = _snapshot(read_context, comparison_run_id, comparison_refs, scope)
    if final_comparison != after or final_new != new:
        raise ValueError("comparison run changed during verification")
    if deepcopy(read_action_receipt(action_receipt_id)) != receipt:
        raise ValueError("action receipt changed during verification")
    return {"classification": "SYNTHETIC_LAB_VERIFY",
            "status": "RECOVERED" if comparison["within_baseline_tolerance"] else "NOT_RECOVERED",
            "original_run_id": original_run_id, "comparison_run_id": comparison_run_id,
            "action_receipt_id": action_receipt_id, "action_receipt_sha256": action_receipt_sha256,
            "original_evidence": original_refs, "comparison_evidence": comparison_refs,
            "recovery_observed_at": times["recovery"].strftime("%Y-%m-%dT%H:%M:%SZ"),
            "measurements": comparison, "causality_established": False,
            "operational_decision": "DENY", "production_authorized": False}


# Archived component observations are not fresh post-Worker verification.
# This adapter computes an independent verdict from existing canonical Evidence,
# without a caller-supplied expected outcome or the fixture's verdict field.
def verify_component_archive(read_context, run_id):
    from enterprise_context import P, digest as canonical_digest
    if not isinstance(run_id,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",run_id):
        raise ValueError("invalid run")
    core,ctx=deepcopy(read_context(run_id))
    run=core["run"]
    if (run["run_id"]!=run_id or run["mode"]!="DEMO"
        or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",run["incident_id"])
        or core.get("production_authorized") is not False
        or ctx.get("classification")!="SYNTHETIC_LAB_CONTEXT"
        or ctx.get("run_id")!=run_id or ctx.get("policy")!="DENY"
        or ctx.get("production_authorized") is not False):
        raise ValueError("unverified archive scope")
    refs=index_references(ctx["evidence"])
    rows=ctx["verified_signals"]
    if any(row["signal"].get("source")=="event:lab-nas-cli-archive" for row in rows):
        from nas_cli_archive import read_archive
        if len(refs)!=9 or len(rows)!=9 or index_references(rows)!=refs:
            raise ValueError("incomplete NAS CLI archive")
        result=read_archive(rows,ctx["root"])
        if result["sim_run_id"]==run_id or deepcopy(read_context(run_id))!=(core,ctx):
            raise ValueError("foreign or changed NAS CLI archive binding")
        return {"classification":"SYNTHETIC_LAB_DIAGNOSTIC_ARCHIVE","run_id":run_id,
                "incident_id":run["incident_id"], "evidence":[refs[k] for k in sorted(refs)],**result}
    if any(row["signal"].get("source")=="event:lab-nas-wire-archive" for row in rows):
        from nas_wire_verify import read_archive
        if len(refs)!=5 or len(rows)!=5 or index_references(rows)!=refs:
            raise ValueError("incomplete NAS wire archive")
        result=read_archive(rows,ctx["root"])
        if result["sim_run_id"]==run_id or deepcopy(read_context(run_id))!=(core,ctx):
            raise ValueError("foreign or changed NAS archive binding")
        return {"classification":"SYNTHETIC_COMPONENT_ARCHIVE_VERIFY", "run_id":run_id,
                "incident_id":run["incident_id"], "evidence":[refs[k] for k in sorted(refs)], **result,
                "fresh_post_action_observation":False,"worker_action_verified":False,"learn_eligible":False,
                "causality_established":False,"action_authorized":False,"production_authorized":False,
                "operational_decision":"DENY"}
    if len(refs)!=3 or index_references(rows)!=refs:
        raise ValueError("exact three archived phases required")
    from dependency_component_archive import SOURCE as DEP_SOURCE, read_archive
    if any(row["signal"].get("source")=="event:"+DEP_SOURCE for row in rows):
        receipt,archived_at,receipt_hash=read_archive([row["signal"] for row in rows],ctx["root"])
        if deepcopy(read_context(run_id))!=(core,ctx):raise ValueError("archive changed during verification")
        return {"classification":"SYNTHETIC_COMPONENT_ARCHIVE_VERIFY","run_id":run_id,
                "incident_id":run["incident_id"],"incident_type":receipt["incident_type"],
                "measurement_classification":receipt["classification"],"archive_stamp":archived_at,
                "receipt_sha256":receipt_hash,"component_verdict":receipt["verdict"],
                "evidence":[refs[k] for k in sorted(refs)],
                "measurements":{p:receipt[p] for p in ("baseline","incident","after")},
                "fresh_post_action_observation":False,"worker_action_verified":False,"learn_eligible":False,
                "causality_established":False,"action_authorized":False,"production_authorized":False,
                "operational_decision":"DENY"}
    specs={
        "CPU_SATURATION":(P+"LINUX-PAR","LAB_BOUNDED_PROCESS_PROXY"),
        "DISK_CAPACITY":(P+"STORAGE-PAR","LAB_LOGICAL_QUOTA"),
        "DB_CONNECTION_SATURATION":(P+"DB-PAY","LAB_SIMULATED_POOL")}
    phases={}; identity=None; events=set()
    for row in rows:
        sig=row["signal"]
        ent=sig["enterprise"]
        if (sig.get("source")!="event:lab-component-archive"
                or set(ent)!={"asset_id","occurred_at","message"}
                or ent["asset_id"]!=ctx["root"]
                or not isinstance(sig.get("event_id"),str) or sig["event_id"] in events):
            raise ValueError("invalid archive provenance")
        events.add(sig["event_id"])
        stamp(ent["occurred_at"])
        data=json.loads(ent["message"])
        if (set(data)!={"classification","phase","incident_type","probe","receipt_sha256"}
            or data["incident_type"] not in specs
            or specs[data["incident_type"]]!=(ctx["root"],data["classification"])
            or not re.fullmatch(r"[a-f0-9]{64}",data["receipt_sha256"])
            or data["phase"] not in ("baseline","incident","after") or data["phase"] in phases
            or type(data["probe"]) is not dict):
            raise ValueError("invalid component phase")
        key=(data["incident_type"],data["classification"],data["receipt_sha256"],ent["occurred_at"])
        if identity is not None and key!=identity:raise ValueError("mixed archive identity")
        identity=key;phases[data["phase"]]=data["probe"]
    kind,classification,receipt_hash,archived_at=identity
    baseline,fault,after=(phases[k] for k in ("baseline","incident","after"))
    if kind=="CPU_SATURATION":
        for row in phases.values():
            if set(row)!={"load_process_active"} or type(row["load_process_active"]) is not bool:raise ValueError("invalid process proxy")
        if baseline["load_process_active"] or not fault["load_process_active"]:raise ValueError("invalid proxy baseline or fault")
        recovered=not after["load_process_active"]
    elif kind=="DISK_CAPACITY":
        for row in phases.values():
            if (set(row)!={"used_bytes","free_bytes","quota_bytes"} or any(type(n) is not int for n in row.values())
                or row["quota_bytes"]!=65536 or not 0<=row["used_bytes"]<=65536
                or row["used_bytes"]+row["free_bytes"]!=65536):raise ValueError("invalid quota probe")
        if baseline["free_bytes"]!=65536 or fault["free_bytes"]!=4096 or after["free_bytes"] not in (4096,65536):raise ValueError("unexpected quota phase")
        recovered=after["free_bytes"]==65536
    else:
        for row in phases.values():
            if (set(row)!={"active_connections","query_ok"} or type(row["active_connections"]) is not int
                or type(row["query_ok"]) is not bool or row["active_connections"] not in (0,3)
                or row["query_ok"]!=(row["active_connections"]==0)):raise ValueError("invalid pool probe")
        if baseline["active_connections"]!=0 or fault["active_connections"]!=3:raise ValueError("invalid pool baseline or fault")
        recovered=after["query_ok"]
    verdict="RECOVERED" if recovered else "NOT_RECOVERED"
    receipt={"incident_type":kind,"classification":classification,**phases,"verdict":verdict,
             "production_authorized":False,"worker_executions":0}
    if kind=="CPU_SATURATION":receipt["cpu_saturation_attested"]=False
    if canonical_digest(receipt)!=receipt_hash:raise ValueError("archive receipt mismatch")
    if deepcopy(read_context(run_id))!=(core,ctx):raise ValueError("archive changed during verification")
    return {"classification":"SYNTHETIC_COMPONENT_ARCHIVE_VERIFY","run_id":run_id,
            "incident_id":run["incident_id"],"incident_type":kind,"measurement_classification":classification,
            "archive_stamp":archived_at,"receipt_sha256":receipt_hash,"component_verdict":verdict,
            "evidence":[refs[k] for k in sorted(refs)],"measurements":phases,
            "fresh_post_action_observation":False,"worker_action_verified":False,"learn_eligible":False,
            "causality_established":False,"action_authorized":False,"production_authorized":False,
            "operational_decision":"DENY"}


def verify_capacity_action(*,read_context,read_receipt,read_policy,original_run_id,
                           comparison_run_id,receipt_id,receipt_sha256,read_workflow=None):
    """Verify fresh local LAB observations; optional independent Temporal readback.

    All readers are trusted owner-side adapters. Evidence is reloaded from
    Core/Evidence, action and consumed admission from independent readbacks.
    The verifier neither acts nor trusts a caller-supplied verdict.
    """
    from datetime import timezone
    from enterprise_context import digest as canonical_digest
    from worker.v3_autonomous_contract import FIELDS,validate_capacity_result,CAPACITY_SCOPES
    if original_run_id==comparison_run_id or not re.fullmatch(r"ACT-[a-f0-9]{32}",receipt_id):
        raise ValueError("distinct runs and action required")
    receipt=deepcopy(read_receipt(receipt_id))
    if receipt["receipt_id"]!=receipt_id or canonical_digest(receipt)!=receipt_sha256:
        raise ValueError("action receipt mismatch")
    used=deepcopy(read_policy(receipt["admission_id"]))
    binding=receipt["binding"]
    kind=binding["incident_type"]
    _,resource=CAPACITY_SCOPES[kind]
    target=binding["lab_action"]["target_id"]
    def load(rid,expected_phases):
        if not re.fullmatch(r"RUN-[A-F0-9]{16}",rid):raise ValueError("invalid run")
        core,ctx=deepcopy(read_context(rid))
        run=core["run"]
        if (run["run_id"]!=rid or run["mode"]!="DEMO" or run["scenario_id"]!="CI-INGEST"
            or run["status"]!="CREATED" or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",run["incident_id"])
            or core.get("production_authorized") is not False or ctx["run_id"]!=rid
            or ctx["classification"]!="SYNTHETIC_LAB_CONTEXT" or ctx["root"]!=resource
            or ctx["policy"]!="DENY" or ctx["production_authorized"] is not False):
            raise ValueError("invalid canonical context")
        refs=index_references(ctx["evidence"])
        rows=ctx["verified_signals"]
        if len(refs)!=len(expected_phases) or index_references(rows)!=refs:raise ValueError("incomplete observations")
        phases={}
        for row in rows:
            sig=row["signal"];ent=sig["enterprise"]
            if (sig["source"]!="event:lab-capacity-live-probe" or ent["asset_id"]!=resource
                or set(ent)!={"asset_id","occurred_at","message"}):raise ValueError("non-live observation")
            data=json.loads(ent["message"])
            phase=data["p"]
            if (phase not in expected_phases or phase in phases or data["t"]!=target
                or set(data)!=({"p","t","m","at","a"} if phase=="after" else {"p","t","m","at"})):
                raise ValueError("wrong phase or target")
            observed=datetime.fromisoformat(data["at"])
            if (observed.utcoffset()!=timezone.utc.utcoffset(None)
                or observed.strftime("%Y-%m-%dT%H:%M:%SZ")!=ent["occurred_at"]):
                raise ValueError("invalid observation time")
            if phase=="after" and data["a"]!=receipt_sha256:raise ValueError("unbound post-action evidence")
            phases[phase]=data
        if set(phases)!=set(expected_phases):raise ValueError("missing phases")
        return core,ctx,refs,phases
    old=load(original_run_id,("baseline","fault"))
    new=load(comparison_run_id,("after",))
    run=old[0]["run"]
    validate_capacity_result(receipt,run,{k:receipt[k] for k in FIELDS},used)
    if (new[0]["run"]["incident_id"]==run["incident_id"] or set(old[2])&set(new[2])
        or canonical_digest([run["incident_id"],original_run_id,[old[2][k] for k in sorted(old[2])]])!=binding["context_sha256"]):
        raise ValueError("unbound comparison")
    phases={**old[3],**new[3]}
    baseline,fault,after=(phases[k]["m"] for k in ("baseline","fault","after"))
    times=[datetime.fromisoformat(phases[k]["at"]) for k in ("baseline","fault","after")]
    consumed,completed=(datetime.fromisoformat(receipt[k]) for k in ("consumed_at","completed_at"))
    if not times[0]<times[1]<consumed<=completed<times[2] or (times[2]-completed).total_seconds()>60:
        raise ValueError("not a fresh post-action observation")
    if kind=="CPU_SATURATION":
        for row in (baseline,fault,after):
            if type(row) is not dict or set(row)!={"load_process_active"} or type(row["load_process_active"]) is not bool:raise ValueError("bad process proxy")
        if baseline["load_process_active"] or not fault["load_process_active"]:raise ValueError("invalid initial fault")
        recovered=not after["load_process_active"]
    elif kind=="DISK_CAPACITY":
        for row in (baseline,fault,after):
            if (type(row) is not dict or set(row)!={"used_bytes","free_bytes","quota_bytes"} or any(type(x) is not int for x in row.values())
                or row["quota_bytes"]!=65536 or not 0<=row["used_bytes"]<=65536 or row["used_bytes"]+row["free_bytes"]!=65536):raise ValueError("bad quota")
        if baseline["free_bytes"]!=65536 or fault["free_bytes"]!=4096:raise ValueError("invalid initial fault")
        recovered=after["free_bytes"]>=32768
    else:
        for row in (baseline,fault,after):
            if (type(row) is not dict or set(row)!={"active_connections","query_ok"}
                or type(row["active_connections"]) is not int or not 0<=row["active_connections"]<=3
                or type(row["query_ok"]) is not bool or row["query_ok"]!=(row["active_connections"]<3)):raise ValueError("bad pool")
        if baseline["active_connections"]!=0 or fault["active_connections"]!=3:raise ValueError("invalid initial fault")
        recovered=after["query_ok"]
    if (load(original_run_id,("baseline","fault"))!=old or load(comparison_run_id,("after",))!=new
        or deepcopy(read_receipt(receipt_id))!=receipt or deepcopy(read_policy(receipt["admission_id"]))!=used):
        raise ValueError("verification inputs changed")
    history = None
    if read_workflow is not None:
        from worker.v3_autonomous_contract import CAPACITY_WORKFLOW,CAPACITY_ACTIVITY
        if not callable(read_workflow):raise ValueError("invalid workflow reader")
        actual,history=deepcopy(read_workflow(original_run_id,{k:receipt[k] for k in FIELDS}))
        names=("workflow_started","activity_scheduled","activity_started","activity_completed","workflow_completed")
        chain=history.get("activity_event_chain")
        if (actual!=receipt or history.get("workflow_id")!=original_run_id
                or history.get("workflow_type")!=CAPACITY_WORKFLOW or history.get("activity_type")!=CAPACITY_ACTIVITY
                or type(history.get("attempt")) is not int or history["attempt"]!=1
                or history.get("receipt_sha256")!=receipt_sha256 or history.get("worker_history_bound") is not True
                or history.get("worker_identity_attested") is not False or type(chain) is not dict or set(chain)!=set(names)
                or any(type(chain[k]) is not int or chain[k]<1 for k in names)
                or [chain[k] for k in names]!=sorted(set(chain.values()))
                or chain["workflow_started"]!=1 or chain["workflow_completed"]!=history.get("history_events")):
            raise ValueError("unverified independent Temporal execution")
        if deepcopy(read_workflow(original_run_id,{k:receipt[k] for k in FIELDS}))!=(actual,history):
            raise ValueError("workflow history changed")
    result={"classification":"SYNTHETIC_LAB_CAPACITY_ACTION_VERIFY","incident_type":kind,
            "original_run_id":original_run_id,"comparison_run_id":comparison_run_id,
            "receipt_id":receipt_id,"receipt_sha256":receipt_sha256,"policy_readback_sha256":canonical_digest(used),
            "status":"RECOVERED" if recovered else "NOT_RECOVERED",
            "original_evidence":[old[2][k] for k in sorted(old[2])],"comparison_evidence":[new[2][k] for k in sorted(new[2])],
            "measurements":phases,"fresh_post_action_observation":True,
            "worker_action_verified":history is not None,"learn_eligible":history is not None and recovered,"causality_established":False,
            "production_authorized":False,"action_authorized":False,"operational_decision":"DENY"}
    if history is not None:
        result["worker_history_sha256"]=canonical_digest(history)
        result["worker_identity_attested"]=False
    return result


def verify_dependency_fixture(*,journal,args,prepared):
    """Measure a fresh post-action LAB proxy, not a Temporal/Worker attestation.

    Private in-process deployment adapter. Reuses the existing fixture probe,
    immutable owner observation and independent verdict algorithm. No endpoint,
    action, admission, or Learn is created. The result is not persisted here.
    """
    from datetime import timezone
    from dependency_admission_journal import DependencyAdmissionJournal
    from dependency_component_archive import digest as canonical_digest, require
    from worker.v3_autonomous_contract import validate_dependency_result
    from lab_service_dependency_fixtures import verify_component, KINDS

    require(type(journal) is DependencyAdmissionJournal,"private journal required")
    args,prepared=deepcopy(args),deepcopy(prepared)
    owner=journal._owner
    with owner._lock:
        original=deepcopy(journal._receipt)
        require(original==owner._receipt and canonical_digest(original["observation"])==original["observation_sha256"],
                "foreign owner observation")
        obs=original["observation"]
        kind=obs["incident_type"]
        target=owner._target
        def scope():
            require(target.target_id==owner._target_id==obs["target_id"]==prepared["target_id"]
                    and target.kind==owner._kind==kind and target.state=="RESTORED"
                    and type(target.attempts) is int and target.attempts==1,
                    "foreign or incomplete local target")
        scope()
        require(prepared["observation_sha256"]==original["observation_sha256"],"foreign observation")
        def read():
            state=journal.read(args["admission_id"])
            require(state["consumed_at"] is not None
                    and state["admission_sha256"]==args["admission_sha256"],"missing consumed admission")
            consumed={"classification":"LAB_POLICY_ADMISSION_CONSUMED",
                      "admission_id":args["admission_id"],"admission_sha256":state["admission_sha256"],
                      "binding":state["record"]["binding"],"consumed_at":state["consumed_at"],
                      "execution_status":"NOT_EXECUTED","production_authorized":False,
                      "operational_decision":"DENY","executed_on_host":False}
            core,ctx=deepcopy(journal._read_context(journal._run_id))
            require(core["production_authorized"] is False and core["run"]["run_id"]==journal._run_id
                    and ctx["production_authorized"] is False and ctx["policy"]=="DENY"
                    and ctx["root"]==obs["resource"],"foreign Core context")
            action=journal.read_fixture_action(args["admission_id"])
            validate_dependency_result(action,core["run"],args,consumed,prepared,kind)
            return state,core,ctx,action
        initial=read()
        action=initial[3]
        completed=datetime.fromisoformat(action["completed_at"])
        def age():
            journal.require_live_fixture_window(args["admission_id"],canonical_digest(action))
            require(0<=(datetime.now(timezone.utc)-completed).total_seconds()<=60,
                    "post-action measurement window expired")
        age()
        after=target.probe()
        scope()
        age()
        require(all(0<s["elapsed_ns"]<=60_000_000_000 for s in after["samples"]),"unbounded probe")
        verdict=verify_component(kind,obs["baseline"],obs["incident"],after)
        require(read()==initial,"receipt or context changed during Verify")
        scope()
        age()
        return {"classification":"SYNTHETIC_E32_LOCAL_FIXTURE_VERIFY",
                "run_id":prepared["run_id"],"incident_id":prepared["incident_id"],
                "incident_type":kind,"target_id":prepared["target_id"],
                "measurement_classification":KINDS[kind],
                "review_id":args["review_id"],"admission_id":args["admission_id"],
                "action_receipt_sha256":canonical_digest(action),
                "observation_sha256":original["observation_sha256"],
                "component_verdict":verdict,
                "measurements":{"baseline":obs["baseline"],"incident":obs["incident"],"after":after},
                "fresh_post_action_observation":True,"worker_action_verified":False,
                "learn_eligible":False,"causality_established":False,"production_authorized":False,
                "action_authorized":False,"operational_decision":"DENY"}


def verify_enterprise_proxy_fixture(*,journal,args):
    """Measure independently of the action return; never invoke restoration.
    Same-process completion witness and exact immutable owner required.
    """
    import time
    from datetime import datetime,timezone
    from enterprise_proxy_admission_journal import EnterpriseProxyAdmissionJournal
    from lab_enterprise_component_proxies import EnterpriseProxy,KINDS,count,digest,require
    from enterprise_proxy_archive import utc
    from worker.v3_autonomous_contract import FIELDS
    require(type(journal) is EnterpriseProxyAdmissionJournal and type(args) is dict and set(args)==FIELDS,
            "private Verify scope")
    args=deepcopy(args)
    owner=journal._owner
    with owner._lock:
        original=deepcopy(journal._receipt)
        owner._check(original)
        o=original["observation"];target=owner._target
        def scope():
            require(type(target) is EnterpriseProxy and target.target_id==owner._target_id==o["target_id"]
                    and target.kind==owner._kind==o["incident_type"] and target.state=="RESTORED",
                    "foreign or inactive Verify target")
        def read():
            state=journal.read(args["admission_id"])
            action=journal.read_fixture_action(args["admission_id"])
            require(all(action[k]==args[k] for k in FIELDS) and state["consumed_at"] is not None
                    and action["binding"]["owner_id"]==o["owner_id"]
                    and action["binding"]["lab_action"]["target_id"]==o["target_id"]
                    and action["binding"]["observation_sha256"]==original["observation_sha256"],
                    "foreign action receipt")
            core,ctx=deepcopy(journal._read_context(journal._run_id))
            require(core["production_authorized"] is False and core["run"]["run_id"]==journal._run_id
                    and core["run"]["incident_id"]==action["binding"]["incident_id"]
                    and ctx["root"]==o["resource"] and ctx["policy"]=="DENY"
                    and ctx["production_authorized"] is False,"foreign Verify context")
            record=journal._ledger.enterprise_preaction_snapshot(journal._ledger.clock,journal._read_context,
                            journal._run_id,journal._review_id)
            require(record["receipt_sha256"]==action["binding"]["review_receipt_sha256"]
                    and record["binding"]["binding_sha256"]==action["binding"]["context_sha256"],
                    "review binding changed")
            journal._guard.verify_committed(record,journal._read_context)
            return state,action,core,ctx,record
        scope()
        initial=read();action=initial[1]
        def age():
            journal.require_live_fixture_window(args["admission_id"],digest(action))
            done=datetime.fromisoformat(action["completed_at"])
            require(done.utcoffset()==timezone.utc.utcoffset(None)
                    and 0<=(datetime.now(timezone.utc)-done).total_seconds()<=60,"Verify wall clock expired")
        age()
        after=target.probe()
        scope();age()
        require(type(after) is dict and set(after)=={"samples","observed_at"},"invalid measurement")
        successes=count(after)
        require(all(s["elapsed_ns"]<=60_000_000_000 for s in after["samples"])
                and utc(after["observed_at"])>=datetime.fromisoformat(action["completed_at"]),
                "invalid post-action probe window")
        count(o["baseline"],"SUCCESS");count(o["incident"],"UNAVAILABLE")
        require(read()==initial,"receipt or context changed during Verify")
        scope();age()
        return {"classification":"SYNTHETIC_ENTERPRISE_PROXY_LOCAL_VERIFY",
                "run_id":journal._run_id,"incident_id":initial[2]["run"]["incident_id"],
                "incident_type":o["incident_type"],"target_id":o["target_id"],"owner_id":o["owner_id"],
                "measurement_classification":KINDS[o["incident_type"]],
                "review_id":args["review_id"],"admission_id":args["admission_id"],
                "action_receipt_sha256":digest(action),"observation_sha256":original["observation_sha256"],
                "component_verdict":"RECOVERED" if successes==5 else "NOT_RECOVERED",
                "measurements":{"baseline":o["baseline"],"incident":o["incident"],"after":after},
                "fresh_post_action_observation":True,"worker_action_verified":False,
                "learn_eligible":False,"causality_established":False,"production_authorized":False,
                "action_authorized":False,"operational_decision":"DENY"}
