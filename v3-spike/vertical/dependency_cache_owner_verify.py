"""Read-only post-action measurement for the fixed, local E32 cache proxy.

Uses the existing probe and verdict calculator; never replays an action or
promotes local fixture measurements to a product Verify/Learn result.
"""
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
import time

from dependency_component_archive import digest, require
from dependency_owner_policy_read import verified_owner_consumption
from lab_service_dependency_fixtures import KINDS, verify_component
from worker.v3_autonomous_contract import FIELDS, match, validate_dependency_result

MAX_AGE = 60


@dataclass(frozen=True)
class CompletionWitness:
    admission_id: str
    receipt_sha256: str
    completed_ns: int
    prepared: dict


def measure_cache_owner(adapter, admission_id, expected_action_sha256):
    from dependency_cache_policy_owner import CachePolicyOwner, CACHE, RESOURCE
    require(type(adapter) is CachePolicyOwner and adapter._enabled() is True
            and match(admission_id, r"LAB-[a-f0-9]{32}")
            and match(expected_action_sha256, r"[a-f0-9]{64}"), "invalid Verify scope")
    owner = adapter._owner
    with owner._lock:
        witness = adapter._completed_action_witness
        require(type(witness) is CompletionWitness and witness.admission_id == admission_id
                and witness.receipt_sha256 == expected_action_sha256,
                "same-process completion witness required")
        p = deepcopy(witness.prepared)
        saved = deepcopy(adapter._receipt)
        obs = saved["observation"]
        target = owner._target

        def scope():
            require(adapter._enabled() is True and owner._target is target
                    and adapter._completed_action_witness == witness and saved == owner._receipt
                    and digest(obs) == saved["observation_sha256"] == p["observation_sha256"]
                    and obs["incident_type"] == owner._kind == target.kind == CACHE
                    and obs["resource"] == RESOURCE
                    and obs["target_id"] == owner._target_id == target.target_id == p["target_id"]
                    and target.state == "RESTORED" and type(target.attempts) is int
                    and target.attempts == 1, "cache owner or scope changed")

        def age():
            require(0 <= time.monotonic_ns() - witness.completed_ns <= MAX_AGE * 10**9,
                    "live Verify window expired")

        def read():
            action = adapter.read_completed(admission_id)
            require(digest(action) == expected_action_sha256, "completion receipt mismatch")
            args = {k:action[k] for k in FIELDS}
            core, ctx = deepcopy(adapter._context(adapter._run_id))
            require(core["production_authorized"] is False
                    and core["run"]["run_id"] == ctx["run_id"] == adapter._run_id
                    and ctx["classification"] == "SYNTHETIC_LAB_CONTEXT"
                    and ctx["production_authorized"] is False and ctx["policy"] == "DENY"
                    and ctx["root"] == RESOURCE, "foreign Core/Twin context")
            used = verified_owner_consumption(adapter._policy, core["run"], args, p)
            validate_dependency_result(action, core["run"], args, used, p, CACHE)
            completed = datetime.fromisoformat(action["completed_at"])
            require(0 <= (datetime.now(timezone.utc)-completed).total_seconds() <= MAX_AGE,
                    "wall clock Verify window expired")
            return action, used, core, ctx

        scope()
        age()
        initial = read()
        scope()
        age()
        after = target.probe()
        scope()
        age()
        verdict = verify_component(CACHE, obs["baseline"], obs["incident"], after)
        require(all(s["elapsed_ns"] <= MAX_AGE * 10**9 for s in after["samples"]),
                "unbounded Verify sample")
        require(read() == initial, "context or receipt changed during Verify")
        scope()
        age()
        return {"classification":"SYNTHETIC_E32_LOCAL_FIXTURE_VERIFY",
                "run_id":p["run_id"],"incident_id":p["incident_id"],"incident_type":CACHE,
                "target_id":p["target_id"],"measurement_classification":KINDS[CACHE],
                "review_id":p["review_id"],"admission_id":admission_id,
                "action_receipt_sha256":expected_action_sha256,
                "observation_sha256":saved["observation_sha256"],"component_verdict":verdict,
                "measurements":{"baseline":obs["baseline"],"incident":obs["incident"],"after":after},
                "fresh_post_action_observation":True,"worker_action_verified":False,
                "learn_eligible":False,"causality_established":False,"production_authorized":False,
                "action_authorized":False,"operational_decision":"DENY"}


def record_cache_owner_verify(adapter):
    """Call after server shutdown, before disposing of the in-process fixture."""
    with adapter._owner._lock:
        w = adapter._completed_action_witness
        if w is None:
            return {"status":"NO_COMPLETION_WITNESS","verification":None}
        result = measure_cache_owner(adapter, w.admission_id, w.receipt_sha256)
        receipt = adapter._attempts.store_verify(w, result)
        require(receipt["record"]["verification"] == result, "Verify durable readback mismatch")
        return {"status":"MEASURED","verification":receipt}
