"""Action boundary for the isolated synthetic E32 cache proxy.

Only Policy can grant/consume. This owner uses its persisted readback, reserves
a local attempt and observes the same fault again immediately before effect.
No HTTP route, configuration changes, generic host action, or Verify verdict.
"""
from copy import deepcopy
from datetime import datetime, timezone
import time

from dependency_cache_owner_attempts import CacheOwnerAttempts
from dependency_component_archive import digest, require
from dependency_owner_policy_read import verified_owner_consumption
from dependency_policy_preflight import guarded_readback_bundle
from dependency_preaction import PreactionOwner
from worker.v3_autonomous_contract import match, validate_dependency_issuance
from worker.v3_dependency_transport import validate_dependency_args
from worker.v3_e32_policy_transport import TEMPORAL_RUN_ID

CACHE = "CACHE_CONNECTION_FAILURE"
RESOURCE = "NODE-CI-ENT-CACHE-PAY"


class CachePolicyOwner:
    def __init__(self, *, owner, ledger, receipt, review_id, run_id, read_context,
                 publication_guard, read_policy, attempts, enabled):
        require(type(owner) is PreactionOwner and type(attempts) is CacheOwnerAttempts
                and all(callable(f) for f in (enabled, read_context, read_policy)),
                "invalid cache owner deployment")
        observation = receipt["observation"]
        require(observation["incident_type"] == CACHE and observation["resource"] == RESOURCE
                and observation["target_id"] == owner._target_id and owner._kind == CACHE,
                "only the bound LAB cache is supported")
        self._owner, self._receipt = owner, deepcopy(receipt)
        self._review_id, self._run_id = review_id, run_id
        self._ledger, self._guard = ledger, publication_guard
        self._context, self._policy = read_context, read_policy
        self._attempts, self._enabled = attempts, enabled
        self._completed_action_witness = None

    def preflight(self, review_id):
        require(review_id == self._review_id and self._enabled() is True,
                "disabled owner or foreign review")
        return guarded_readback_bundle(self._ledger, self._owner, self._receipt,
            self._review_id, self._run_id, self._context, publication_guard=self._guard,
            enabled=True)

    def _run(self):
        core, _ = self._context(self._run_id)
        require(core["production_authorized"] is False
                and core["run"]["run_id"] == self._run_id, "foreign Core run")
        return deepcopy(core["run"])

    def read_plan(self, admission_id):
        require(self._enabled() is True and match(admission_id, r"LAB-[a-f0-9]{32}"),
                "disabled owner or invalid admission")
        state = self._policy(admission_id)
        run = self._run()
        prepared = self.preflight(self._review_id)["prepared"]
        args = dict(admission_id=admission_id, admission_sha256=state["admission_sha256"],
                    review_id=self._review_id, plan_sha256=digest(prepared))
        validate_dependency_issuance(run, args, state, prepared, CACHE)
        return {"prepared": prepared, "incident_type": CACHE,
                "admission_sha256": args["admission_sha256"]}

    def restore(self, body):
        require(self._enabled() is True and type(body) is dict, "disabled owner")
        args = dict(body)
        require(args.pop("workflow_id", None) == self._run_id, "foreign workflow")
        if "temporal_run_id" in args:
            temporal_run_id = args.pop("temporal_run_id")
            require(match(temporal_run_id, TEMPORAL_RUN_ID), "invalid native Temporal execution")
        else:
            temporal_run_id = None
        validate_dependency_args(args)
        require(args["review_id"] == self._review_id, "foreign review")
        run = self._run()
        prepared = self.preflight(self._review_id)["prepared"]
        used = verified_owner_consumption(self._policy, run, args, prepared)
        require(self._enabled() is True, "disabled owner")
        self._attempts.reserve(run, args, used, prepared, temporal_run_id=temporal_run_id)
        owner = self._owner
        with owner._lock:
            require(self._run() == run and self.preflight(self._review_id)["prepared"] == prepared,
                    "live cache plan changed")
            live = owner.read_for_review(self._receipt)
            deadline = owner.admission_deadline(self._receipt)
            require(live["target_id"] == prepared["target_id"]
                    and live["observation_sha256"] == prepared["observation_sha256"]
                    and deadline == prepared["deadline_monotonic_ns"]
                    and self._enabled() is True and time.monotonic_ns() < deadline,
                    "cache owner moved or timed out")
            owner._target.restore(target_id=prepared["target_id"])
            require(owner._target.attempts == 1 and owner._target.state == "RESTORED",
                    "incomplete fixture effect")
            completed_ns = time.monotonic_ns()
            result = dict(args, classification="SYNTHETIC_E32_LOCAL_FIXTURE_ACTION",
                status="FIXTURE_ACTION_COMPLETED", binding=used["binding"],
                policy_readback_sha256=digest(used), consumed_at=used["consumed_at"],
                completed_at=datetime.now(timezone.utc).isoformat(),
                worker_action_verified=False, learn_eligible=False, production_authorized=False,
                executed_on_host=False, operational_decision="DENY")
            persisted = self._attempts.complete(run, args, used, prepared, result)
            from dependency_cache_owner_verify import CompletionWitness
            self._completed_action_witness = CompletionWitness(
                args["admission_id"], digest(persisted), completed_ns, deepcopy(prepared))
            return persisted

    def read_completed(self, admission_id):
        require(self._enabled() is True, "disabled owner")
        result = self._attempts.read_completed(admission_id)
        require(result.get("review_id") == self._review_id
                and result["binding"].get("run_id") == self._run_id
                and result["binding"]["lab_action"].get("target_id") == self._owner._target_id,
                "foreign completion")
        return result
