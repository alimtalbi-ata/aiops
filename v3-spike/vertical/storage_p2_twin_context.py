"""Read-only P2 SAN replication advisory with explicit synthetic Twin reference.

Trusted coordinator only: readback, binding and graph are server-owned ports.
No discovery, new graph edge, asset equivalence, write, action or public route.
"""
from datetime import datetime, timezone
import re
from enterprise_context import Graph, P, digest

RUN=r"RUN-[A-F0-9]{16}"
HEX=r"[a-f0-9]{64}"
CORE={"run_id","incident_id","mode","synthetic","status","scenario_id","target",
      "simulator_instance","revision","sim_run_id","profile","input_sha256","version"}


def need(ok):
    if not ok:
        raise ValueError("unverified_storage_twin_context")


def matched(value, pattern):
    return type(value) is str and re.fullmatch(pattern,value) is not None


def graph_digest(graph):
    return digest({"nodes":sorted(graph.nodes.values(),key=lambda n:n["node_id"]),
                   "edges":sorted(graph.edges)})


def prepare(readback, binding, raw_graph, now):
    need(type(readback) is dict and readback.get("classification")=="V3_STORAGE_DIAGNOSIS_INPUT_READBACK_ONLY"
         and all(readback.get(k) is False for k in ("twin_asset_binding_verified","model_inference_performed",
              "action_authorized","physical_io_verified","production_authorized"))
         and readback.get("root_cause")=="UNKNOWN")
    core,ref,obs=(readback[k] for k in ("storage_binding","evidence_ref","model_observations"))
    need(type(core) is dict and set(core)==CORE and core["mode"]=="DEMO" and core["synthetic"] is True
         and core["status"]=="CREATED" and core["scenario_id"]=="SAN_REPLICATION_LAG"
         and core["target"]=="lab-array-01" and matched(core["run_id"],RUN)
         and matched(core["sim_run_id"],RUN) and core["run_id"]!=core["sim_run_id"]
         and matched(core["incident_id"],r"INC-[A-Za-z0-9-]{1,90}")
         and matched(core["simulator_instance"],r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
         and matched(core["profile"],r"[a-z0-9][a-z0-9-]{0,40}") and matched(core["input_sha256"],HEX)
         and all(type(core[k]) is int and 0<core[k]<=2**53-1 for k in ("revision","version")))
    need(type(ref) is dict and set(ref)=={"run_id","evidence_id","payload_hash"}
         and ref["run_id"]==core["run_id"] and matched(ref["evidence_id"],r"EVD-[A-F0-9]{16}")
         and matched(ref["payload_hash"],HEX))
    need(type(obs) is dict and set(obs)=={"source","run_id","incident_id","observed_at","target","signals"}
         and obs["source"]=="SYNTHETIC_LAB_STORAGE"
         and all(obs[k]==core[k] for k in ("run_id","incident_id","target"))
         and matched(obs["observed_at"],r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z"))
    stamp=datetime.fromisoformat(obs["observed_at"])
    need(isinstance(now,datetime) and now.tzinfo is not None and 0<=(now-stamp).total_seconds()<=60)
    # No automatic mapping from lab-array-01 to Paris/Lyon.
    need(type(binding) is dict and set(binding)=={"classification","storage_binding","evidence_ref",
         "reference_root","topology_sha256"} and binding["classification"]=="RELATED_LAB_STORAGE_CONTEXT_NOT_ASSET_EQUIVALENCE"
         and binding["storage_binding"]==core and binding["evidence_ref"]==ref)
    graph=Graph(raw_graph)
    root=binding["reference_root"]
    need(root in (P+"STORAGE-PAR",P+"STORAGE-LYO") and root in graph.nodes
         and graph.nodes[root]["type"]=="storage" and graph_digest(graph)==binding["topology_sha256"])
    exposure=graph.synthetic_exposure(root)
    signals=obs["signals"]
    need(type(signals) is dict and all(type(signals.get(k)) is int and 0<=signals[k]<2**53-1
         for k in ("replication_lag_seconds","replication_rpo_seconds"))
         and signals["replication_rpo_seconds"]>0
         and all(type(signals.get(k)) is bool for k in ("replication_link_up","target_within_rpo")))
    lag,rpo=signals["replication_lag_seconds"],signals["replication_rpo_seconds"]
    need(not signals["target_within_rpo"] or (signals["replication_link_up"] and lag<=rpo))
    # Strict integer lag > RPO is equivalent to GTE RPO+1. No generic SLO.
    candidates=[{"candidate_id":"C001","evidence_ids":["O001"],"resource":"LAB_STORAGE_TARGET",
        "metric":"replication_lag_seconds","unit":"seconds","sample_values":[lag],
        "threshold":rpo+1,"alert_if":"GTE"}] if lag>rpo else []
    wire={"classification":"MODEL_GENERATED_OBSERVATION_REVIEW_ONLY","candidates":candidates}
    return {"classification":"V3_STORAGE_P2_TWIN_REFERENCE_CONTEXT","run_id":core["run_id"],
            "incident_id":core["incident_id"],"evidence_ref":ref,"storage_binding":core,
            "observed_at":obs["observed_at"],"reference_root":root,"topology_sha256":graph_digest(graph),
            "relationship":binding["classification"],"exposure":exposure,"wire":wire,
            "replication_link_up":signals["replication_link_up"],"target_within_rpo":signals["target_within_rpo"],
            "root_cause":"UNKNOWN","action_authorized":False,"physical_io_verified":False,
            "production_authorized":False}


def review(load, analyst_provider, critic_provider, *, clock=lambda:datetime.now(timezone.utc), timeout_seconds=30):
    """Reuse E30 transport/citation checks, not E30 persistence or incident claims."""
    from dual_model_advisory import call,config,_validate,AdvisoryRejection
    from ai_invocation_ledger import validate_receipt
    from copy import deepcopy
    need(type(timeout_seconds) is int and 1<=timeout_seconds<=120)
    a,c=config(analyst_provider),config(critic_provider)
    need(a["model"]!=c["model"] and a["endpoint"]!=c["endpoint"])
    def current():
        return prepare(*load(),clock())
    pinned=deepcopy(current())
    wire=pinned["wire"]
    candidates={x["candidate_id"]:x for x in wire["candidates"]}
    out={"classification":"V3_STORAGE_P2_MODELED_ADVISORY_ONLY","context_sha256":digest(pinned),
         "run_id":pinned["run_id"],"incident_id":pinned["incident_id"],"evidence_ref":pinned["evidence_ref"],
         "state":"UNKNOWN","reason":"NO_NUMERIC_RPO_CROSSING","analyst":None,"critic":None,
         "invocations":[],"root_cause":"UNKNOWN","causality_established":False,
         "action_authorized":False,"production_authorized":False,"physical_io_verified":False,
         "receipt_persisted":False,"model_independence_attested":False,"operational_decision":"DENY"}
    def stable():
        try:
            return current()==pinned
        except (ValueError,KeyError,TypeError,OSError):
            return False
    if not candidates:
        return out
    out["reason"]="MODEL_REVIEW_INCOMPLETE"
    for role,provider in (("ANALYST",a),("CRITIC",c)):
        if not stable():
            out["reason"]="CONTEXT_CHANGED_OR_EXPIRED"
            return out
        payload=deepcopy(wire)
        if role=="CRITIC":
            payload["analyst_selection"]=deepcopy(out["analyst"])
        answer,receipt=call(role,provider,payload,timeout_seconds,domain="MODELED_OBSERVATION_V1")
        if receipt["status"]=="RECEIVED":
            try:
                checked=_validate(answer,candidates,role,"C001" if role=="CRITIC" else None)
            except AdvisoryRejection as exc:
                receipt.update(status="REJECTED",rejection_code=str(exc))
            else:
                receipt["status"]="VALIDATED"
        out["invocations"].append(validate_receipt(receipt))
        if not stable():
            out["reason"]="CONTEXT_CHANGED_OR_EXPIRED"
            return out
        if receipt["status"]!="VALIDATED":
            return out
        out[role.lower()]=checked
        if checked["verdict"]=="ABSTAIN":
            out["reason"]="MODEL_ABSTAINED"
            return out
    out["state"]="DISPUTED" if out["critic"]["verdict"]=="CHALLENGE_CANDIDATE" else "MODELED_ALERT_REVIEWED"
    out["reason"]="MODEL_CHALLENGE" if out["state"]=="DISPUTED" else "RPO_THRESHOLD_COMPATIBILITY_ONLY"
    return out
