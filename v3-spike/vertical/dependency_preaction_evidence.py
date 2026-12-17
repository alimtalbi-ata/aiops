"""E32 observation codec for the existing Core/Evidence ingestion path.

A durable readback is historical evidence only. It never renews the owner's
monotonic freshness window, establishes a cause, or grants action authority.
"""
import json
import re
from copy import deepcopy
from dependency_component_archive import ROOTS, STATUS, digest, encode, require, timestamp
from dependency_preaction import PreactionOwner, MAX_AGE_NS
from lab_service_dependency_fixtures import KINDS, N, verify_component
from evidence_retrieval import index_references

SOURCE = "lab-dependency-preaction"
PHASES = ("baseline", "incident")

def validate(receipt):
    require(type(receipt) is dict and set(receipt) == {"observation", "observation_sha256"},
            "invalid preaction receipt")
    body = receipt["observation"]
    require(type(body) is dict and set(body) == {
        "classification", "incident_type", "measurement_classification", "resource", "target_id",
        *PHASES, "baseline_to_incident_ns", "action_authorized", "production_authorized",
        "operational_decision"}, "invalid observation fields")
    kind = body["incident_type"]
    require(type(kind) is str and kind in ROOTS
            and body["classification"] == "SYNTHETIC_DEPENDENCY_PREACTION_ONLY"
            and body["measurement_classification"] == KINDS[kind]
            and body["resource"] == ROOTS[kind]
            and type(body["target_id"]) is str and re.fullmatch("[a-f0-9]{32}", body["target_id"])
            and type(body["baseline_to_incident_ns"]) is int
            and 0 < body["baseline_to_incident_ns"] <= MAX_AGE_NS
            and body["action_authorized"] is False and body["production_authorized"] is False
            and body["operational_decision"] == "DENY", "invalid preaction scope")
    require(verify_component(kind, body["baseline"], body["incident"], body["incident"])
            == "NOT_RECOVERED", "invalid measured fault")
    require(all(s["elapsed_ns"] <= MAX_AGE_NS for phase in PHASES for s in body[phase]["samples"])
            and receipt["observation_sha256"] == digest(body), "invalid observation digest or duration")
    return body

def observation_rows(receipt, stamp):
    """Pure historical codec. Only owner_rows checks a currently live target."""
    body = validate(receipt)
    timestamp(stamp)
    h = receipt["observation_sha256"]
    result = []
    for phase in PHASES:
        message = encode({"h": h, "p": phase, "t": body["target_id"],
                          "d": body["baseline_to_incident_ns"],
                          "s": [[STATUS.index(s["status"]), s["elapsed_ns"]] for s in body[phase]["samples"]]})
        require(len(message) <= 256, "observation exceeds event bound")
        result.append({"id": f"pre-{h[:32]}-{phase}", "kind": "event", "source": SOURCE,
                       "resource": body["resource"], "tenant": "synthetic-demo", "synthetic": True,
                       "severity": "critical" if phase == "incident" else "warning",
                       "enterprise": {"asset_id": body["resource"], "occurred_at": stamp, "message": message}})
    return result

def owner_rows(owner, receipt, stamp):
    require(type(owner) is PreactionOwner, "deployment owner required")
    owner.read_for_review(receipt)
    return observation_rows(receipt, stamp)

def read_observation(signals, root):
    require(type(signals) is list and len(signals) == 2 and root in ROOTS.values(), "invalid preaction corpus")
    kind = next(k for k, v in ROOTS.items() if v == root)
    phases, identity = {}, None
    for sig in signals:
        require(type(sig) is dict and set(sig) == {"event_id", "source", "sha256", "enterprise"}
                and sig["source"] == "event:" + SOURCE, "invalid preaction source")
        ent = sig["enterprise"]
        require(type(ent) is dict and set(ent) == {"asset_id", "occurred_at", "message"}
                and ent["asset_id"] == root and type(ent["message"]) is str
                and len(ent["message"]) <= 256, "invalid preaction event")
        timestamp(ent["occurred_at"])
        data = json.loads(ent["message"])
        require(type(data) is dict and set(data) == {"h", "p", "t", "d", "s"}
                and encode(data) == ent["message"], "invalid preaction message")
        phase = data["p"]
        require(type(phase) is str and phase in PHASES and phase not in phases
                and type(data["h"]) is str and re.fullmatch("[a-f0-9]{64}", data["h"])
                and sig["event_id"] == f"pre-{data['h'][:32]}-{phase}"
                and type(data["t"]) is str and re.fullmatch("[a-f0-9]{32}", data["t"])
                and type(data["d"]) is int and 0 < data["d"] <= MAX_AGE_NS, "invalid preaction identity")
        key = (data["h"], data["t"], data["d"], ent["occurred_at"])
        require(identity is None or identity == key, "mixed preaction observations")
        identity = key
        require(type(data["s"]) is list and len(data["s"]) == N, "invalid preaction samples")
        samples = []
        for s in data["s"]:
            require(type(s) is list and len(s) == 2 and type(s[0]) is int
                    and 0 <= s[0] < len(STATUS) and type(s[1]) is int
                    and 0 < s[1] <= MAX_AGE_NS, "invalid preaction sample")
            samples.append({"status": STATUS[s[0]], "elapsed_ns": s[1]})
        n = sum(s["status"] == "SUCCESS" for s in samples)
        phases[phase] = {"samples": samples, "successes": n, "failures": N-n}
    h, target, delta, stamp = identity
    receipt = {"observation": {"classification": "SYNTHETIC_DEPENDENCY_PREACTION_ONLY",
                "incident_type": kind, "measurement_classification": KINDS[kind], "resource": root,
                "target_id": target, **phases, "baseline_to_incident_ns": delta,
                "action_authorized": False, "production_authorized": False, "operational_decision": "DENY"},
                "observation_sha256": h}
    validate(receipt)
    # Verify normalized signal hashes as well as the lossless receipt digest.
    from ingestion_demo import ingest
    canonical = ingest(observation_rows(receipt, stamp))["incidents"][0]["evidence"]
    require(sorted(signals, key=lambda x: x["event_id"]) == canonical, "normalized signal mismatch")
    return receipt, stamp

def readback(read_context, run_id):
    """Read an independently verified Core/Twin/Evidence projection, not a live owner."""
    require(type(run_id) is str and re.fullmatch(r"RUN-[A-F0-9]{16}", run_id), "invalid run")
    core, ctx = deepcopy(read_context(run_id))
    run = core["run"]
    require(run["run_id"] == run_id and run["mode"] == "DEMO"
            and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", run["incident_id"])
            and core.get("production_authorized") is False
            and ctx.get("classification") == "SYNTHETIC_LAB_CONTEXT"
            and ctx.get("run_id") == run_id and ctx.get("policy") == "DENY"
            and ctx.get("production_authorized") is False, "invalid preaction run scope")
    refs = index_references(ctx["evidence"])
    rows = ctx["verified_signals"]
    require(len(refs) == 2 and index_references(rows) == refs, "invalid preaction evidence scope")
    receipt, stamp = read_observation([r["signal"] for r in rows], ctx["root"])
    require(deepcopy(read_context(run_id)) == (core, ctx), "preaction context changed")
    return {"classification": "SYNTHETIC_PREACTION_OBSERVATION_READBACK",
            "run_id": run_id, "incident_id": run["incident_id"], "receipt": receipt,
            "recorded_at": stamp, "evidence": [refs[k] for k in sorted(refs)],
            "live_freshness_attested": False, "root_cause": "UNKNOWN",
            "action_authorized": False, "production_authorized": False,
            "worker_action_verified": False, "learn_eligible": False, "operational_decision": "DENY"}
