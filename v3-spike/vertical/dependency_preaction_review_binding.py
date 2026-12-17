"""Bind exact E32 review inputs to three normalized Evidence references.

The review bundle is supplied by the deployment-owned review, not an API caller.
A hash checks consistency, not provider authenticity. Readback is advisory only.
"""
import re
from copy import deepcopy
from dependency_component_archive import STATUS, digest, encode, require
from dependency_preaction import PreactionOwner, MAX_AGE_NS
from dependency_preaction_evidence import validate, observation_rows, read_observation
from lab_service_dependency_fixtures import verify_component
from dual_model_advisory import _validate
from ai_invocation_ledger import validate_receipt
from ingestion_demo import ingest
from evidence_retrieval import index_references

SOURCE = "lab-dependency-preaction-review"
ALIASES = ["O001", "O002", "O003"]
DENIED = ("persisted_evidence", "causality_established", "model_independence_attested",
          "worker_action_verified", "learn_eligible", "action_authorized", "production_authorized")

def validate_bundle(receipt, bundle):
    body = validate(receipt)
    require(type(bundle) is dict and set(bundle) == {"review", "fresh_probe"}, "invalid bundle")
    review, probe = bundle["review"], bundle["fresh_probe"]
    require(verify_component(body["incident_type"], body["baseline"], probe, probe) == "NOT_RECOVERED"
            and all(s["elapsed_ns"] <= MAX_AGE_NS for s in probe["samples"]), "invalid fresh probe")
    require(type(review) is dict and set(review) == {"classification", "incident_type", "resource", "target_id",
            "observation_sha256", "observation_aliases", "state", "analyst", "critic", "invocations",
            "root_cause", "confidence", "operational_decision", "review_sha256", *DENIED}, "invalid review fields")
    require(review["classification"] == "SYNTHETIC_DEPENDENCY_PREACTION_MODEL_REVIEW"
            and all(review[k] == body[k] for k in ("incident_type", "resource", "target_id"))
            and review["observation_sha256"] == receipt["observation_sha256"]
            and review["observation_aliases"] == dict(zip(ALIASES, map(digest, (body["baseline"], body["incident"], probe))))
            and review["review_sha256"] == digest({k:v for k,v in review.items() if k != "review_sha256"})
            and review["root_cause"] == "UNKNOWN" and review["confidence"] is None
            and review["operational_decision"] == "DENY" and all(review[k] is False for k in DENIED),
            "unbound review")
    calls = review["invocations"]
    require(type(calls) is list and 1 <= len(calls) <= 2, "invalid calls")
    calls = [validate_receipt(c) for c in calls]
    require([c["role"] for c in calls] == ["ANALYST", "CRITIC"][:len(calls)]
            and all(c["prompt_version"] == "E32_V1" for c in calls)
            and (len(calls) == 1 or calls[0]["model"] != calls[1]["model"]), "invalid role sequence")
    selected = None
    for i, role in enumerate(("analyst", "critic")):
        answer = review[role]
        if i >= len(calls) or calls[i]["status"] != "VALIDATED":
            require(answer is None and len(calls) <= i+1, "unvalidated output")
            continue
        require(type(answer) is dict and set(answer) == {"candidate_id", "observation_aliases", "verdict"},
                "invalid answer")
        require(i == 0 or selected == "C001", "critic without selection")
        wire = {"candidate_id": answer["candidate_id"], "evidence_ids": answer["observation_aliases"],
                "verdict": answer["verdict"]}
        require(_validate(wire, {"C001": {"evidence_ids": ALIASES}}, role.upper(), selected) == wire,
                "invalid citations")
        if answer["verdict"] == "ABSTAIN":
            require(len(calls) == i+1, "call after abstention")
        if i == 0:
            selected = answer["candidate_id"]
    critic = review["critic"]
    expected = {"AGREE_CANDIDATE": "OBSERVATION_SUPPORTED", "CHALLENGE_CANDIDATE": "DISPUTED"}.get(
        critic["verdict"] if critic else None, "UNKNOWN")
    require(review["state"] == expected, "invalid review state")
    return review

def review_rows(receipt, bundle, stamp):
    """Three rows must be published as a single batch, not appended to an old Run."""
    review = validate_bundle(receipt, bundle)
    rows = observation_rows(receipt, stamp)
    h = review["review_sha256"]
    message = encode({"h": receipt["observation_sha256"], "r": h,
                      "s": [[STATUS.index(s["status"]), s["elapsed_ns"]] for s in bundle["fresh_probe"]["samples"]]})
    require(len(message) <= 256, "fresh sample exceeds event bound")
    fresh = deepcopy(rows[1])
    fresh.update(id="pre-review-"+h[:32]+"-fresh", source=SOURCE)
    fresh["enterprise"]["message"] = message
    return rows+[fresh]

def owner_review_rows(owner, receipt, bundle, stamp):
    require(type(owner) is PreactionOwner, "deployment owner required")
    owner.read_for_review(receipt)
    return review_rows(receipt, bundle, stamp)

def bind_readback(read_context, run_id, bundle):
    """Use trusted context and review readers; this does not persist the review."""
    require(type(run_id) is str and re.fullmatch(r"RUN-[A-F0-9]{16}", run_id), "invalid run")
    core, ctx = deepcopy(read_context(run_id))
    run = core["run"]
    require(run["run_id"] == run_id and run["mode"] == "DEMO"
            and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", run["incident_id"])
            and core.get("production_authorized") is False
            and ctx.get("classification") == "SYNTHETIC_LAB_CONTEXT"
            and ctx.get("run_id") == run_id and ctx.get("policy") == "DENY"
            and ctx.get("production_authorized") is False, "invalid run scope")
    refs = index_references(ctx["evidence"])
    rows = ctx["verified_signals"]
    require(len(refs) == 3 and index_references(rows) == refs, "invalid review evidence corpus")
    signals = [r["signal"] for r in rows]
    base = [s for s in signals if s["source"] != "event:"+SOURCE]
    receipt, stamp = read_observation(base, ctx["root"])
    expected = review_rows(receipt, bundle, stamp)
    canonical = ingest(expected)["incidents"][0]["evidence"]
    require(sorted(signals, key=lambda s:s["event_id"]) == canonical, "review signal mismatch")
    by_event = {r["signal"]["event_id"]:refs[r["evidence_id"]] for r in rows}
    bindings = dict(zip(ALIASES, (by_event[r["id"]] for r in expected)))
    require(deepcopy(read_context(run_id)) == (core, ctx), "review context changed")
    result = {"classification":"SYNTHETIC_E32_REVIEW_EVIDENCE_BINDING", "run_id":run_id,
              "incident_id":run["incident_id"], "target_id":receipt["observation"]["target_id"],
              "observation_sha256":receipt["observation_sha256"], "review_sha256":bundle["review"]["review_sha256"],
              "state":bundle["review"]["state"], "bindings":bindings,
              "review_persisted":False, "live_freshness_attested":False, "root_cause":"UNKNOWN",
              "action_authorized":False, "production_authorized":False, "worker_action_verified":False,
              "learn_eligible":False, "operational_decision":"DENY"}
    return {**result, "binding_sha256":digest(result)}
