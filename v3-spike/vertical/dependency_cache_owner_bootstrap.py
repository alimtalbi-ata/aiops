"""Deployment wiring for one synthetic E32 cache owner. No action driver."""
from contextlib import contextmanager
import os
import time
from pathlib import Path

from dependency_cache_owner_attempts import CacheOwnerAttempts
from dependency_cache_canonical_snapshot import FILENAME, seal
from dependency_cache_policy_owner import CachePolicyOwner
from dependency_cache_owner_verify import CompletionWitness, MAX_AGE, record_cache_owner_verify
from lab_service_dependency_fixtures import DependencyFixture
from dependency_component_archive import digest, require
from dependency_owner_http import dependency_owner_server
from dependency_owner_policy_read import READER, owner_policy_reader
from worker.v3_autonomous_contract import match

ACTION = "V3_DEPENDENCY_ACTIVITY_TOKEN"
READ = "V3_DEPENDENCY_READBACK_TOKEN"
PREFLIGHT = "V3_DEPENDENCY_POLICY_READBACK_TOKEN"


def enabled():
    return (os.environ.get("AIOPS_V3_E32_CACHE_POLICY_OWNER") == "1"
            and os.environ.get("AIOPS_V3_E32_POLICY_READBACK") == "1"
            and os.environ.get("E32_OWNER_INTERNAL_LAB") == "1")


def role_config():
    require(enabled(), "independent cache owner mode disabled")
    keys = (ACTION, READ, PREFLIGHT, READER, "V3_LAB_TOKEN")
    values = tuple(os.environ.get(k) for k in keys)
    require(all(match(v, r"[a-f0-9]{64}") for v in values) and len(set(values)) == len(values),
            "independent cache owner requires distinct private roles")
    for key in ("AIOPS_INTERNAL_TOKEN", "V3_E32_CACHE_ISSUER_TOKEN", "V3_E32_CACHE_CONSUMER_TOKEN"):
        require(os.environ.get(key) not in values[:4], "cache owner credentials overlap")
    return values[:3]


def reinject_completed_cache_fault(adapter):
    """Fixed negative LAB recipe, not an action, probe, verdict or receipt writer.

    Only called after private owner server shutdown. The same-process witness
    and independently persisted completion must exist before modifying the
    disposable loopback proxy. Retain the single original attempt and let the
    normal Verify reader measure the resulting availability.
    """
    require(type(adapter) is CachePolicyOwner and adapter._enabled() is True,
            "private cache owner required")
    owner = adapter._owner
    with owner._lock:
        w = adapter._completed_action_witness
        target = owner._target
        require(type(w) is CompletionWitness
                and 0 <= time.monotonic_ns()-w.completed_ns <= MAX_AGE*10**9
                and type(target) is DependencyFixture
                and target.kind == "CACHE_CONNECTION_FAILURE"
                and target.target_id == owner._target_id == w.prepared["target_id"]
                and target.state == "RESTORED" and type(target.attempts) is int
                and target.attempts == 1 and target.server is not None,
                "same completed LAB cache action required")
        action = adapter.read_completed(w.admission_id)
        require(digest(action) == w.receipt_sha256
                and action["binding"]["run_id"] == adapter._run_id == w.prepared["run_id"]
                and action["binding"]["incident_id"] == w.prepared["incident_id"]
                and 0 <= time.monotonic_ns()-w.completed_ns <= MAX_AGE*10**9,
                "missing or stale durable completion")
        with target.server.state_lock:
            require(target.server.failed is False, "cache fault already present")
            target.server.failed = True


@contextmanager
def cache_policy_owner_window(*, owner, ledger, receipt, review_id, run_id, read_context,
                              publication_guard, db_path, source_sha, on_verify=None,
                              capture_canonical=False, simulate_non_recovery=False):
    require(match(source_sha, r"[a-f0-9]{40}"), "invalid source identity")
    require(on_verify is None or callable(on_verify), "invalid private Verify sink")
    require(type(capture_canonical) is bool and type(simulate_non_recovery) is bool
            and (not simulate_non_recovery or (capture_canonical and callable(on_verify))),
            "invalid canonical snapshot profile")
    action_token, read_token, preflight_token = role_config()
    path = Path(db_path)
    require(path.is_absolute() and path.parent.is_dir() and not path.is_symlink(),
            "private owner state path required")
    adapter = CachePolicyOwner(owner=owner, ledger=ledger, receipt=receipt, review_id=review_id,
        run_id=run_id, read_context=read_context, publication_guard=publication_guard,
        read_policy=owner_policy_reader(), attempts=CacheOwnerAttempts(path), enabled=enabled)
    packet = adapter.preflight(review_id)
    prepared = packet["prepared"]
    require(prepared["run_id"] == run_id and prepared["review_id"] == review_id
            and prepared["action_authorized"] is False and prepared["production_authorized"] is False,
            "foreign cache owner handoff")
    if capture_canonical:
        seal(path.with_name(FILENAME), prepared, packet["snapshot"]["record"], source_sha)
    with dependency_owner_server(None, action_token=action_token, read_token=read_token, enabled=enabled,
            internal_lab=True, review_id=review_id, cache_owner=adapter, policy_preflight_token=preflight_token):
        window = owner.review_timeout(receipt, 45)
        yield {"classification":"E32_CACHE_POLICY_OWNER_READY_ONLY", "source_sha":source_sha,
               "review_id":review_id, "run_id":run_id, "incident_id":prepared["incident_id"],
               "resource":receipt["observation"]["resource"], "target_id":prepared["target_id"],
               "plan_sha256":digest(prepared), "window_seconds":window,
               "action_authorized":False, "production_authorized":False}
    if simulate_non_recovery:
        reinject_completed_cache_fault(adapter)
    if on_verify is not None:
        on_verify(record_cache_owner_verify(adapter))
