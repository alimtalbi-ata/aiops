"""Independent Policy journal for one disposable cache-Payments recovery.

Not mounted as an HTTP endpoint. Service composition must supply a private
Policy connection, the existing owner/canonical readers, and a deployment
opt-in. A consumed entry is NOT_EXECUTED and cannot attest Verify or Learn.
"""
from .lab_admission_journal import AdmissionJournal
from .lab_authority import verified_e32_dependency_context
from .lab_autonomy import digest

PROFILE = "E32_DISPOSABLE_DEPENDENCY_LAB_V1"
INCIDENT = "CACHE_CONNECTION_FAILURE"
RESOURCE = "NODE-CI-ENT-CACHE-PAY"
ACTION = "RESTORE_LAB_CACHE_PROXY"


class E32CacheAdmissionJournal(AdmissionJournal):
    def __init__(self, connect, load_guarded_owner, *, enabled, readers=None):
        if not callable(enabled) or enabled() is not True:
            raise ValueError("E32 cache admission is disabled")
        if not callable(load_guarded_owner):
            raise ValueError("E32 cache owner loader required")
        self._owner = load_guarded_owner
        self._readers = readers
        super().__init__(connect, None, enabled)

    def _eligible(self, review_id):
        if self._enabled() is not True:
            raise ValueError("E32 cache admission is disabled")
        p, canonical = verified_e32_dependency_context(
            review_id, self._owner, readers=self._readers)
        if (self._enabled() is not True or canonical["resource"] != RESOURCE
                or canonical["evidence_count"] != 3
                or canonical["plan_sha256"] != digest(p)
                or any(canonical[k] != p[k] for k in (
                    "review_id", "run_id", "incident_id", "target_id"))):
            raise ValueError("E32 cache admission context changed")
        return {
            "review_id": review_id, "run_id": p["run_id"],
            "incident_id": p["incident_id"], "workflow_id": p["run_id"],
            "plan_sha256": canonical["plan_sha256"],
            "context_sha256": p["binding_sha256"],
            "review_receipt_sha256": p["receipt_sha256"],
            "observation_sha256": p["observation_sha256"],
            "deadline_monotonic_ns": p["deadline_monotonic_ns"],
            "lab_action": {"action": ACTION, "resource": RESOURCE,
                           "target_id": p["target_id"]},
            "rule": PROFILE, "profile": PROFILE,
            "incident_type": INCIDENT, "max_attempts": 1,
        }

    def _check_commit_boundary(self, binding):
        # The write lock can wait. Re-read inside it using the target owner's
        # own freshness check, without extending its deadline or comparing
        # monotonic clock values across services.
        if self._eligible(binding["review_id"]) != binding:
            raise ValueError("E32 cache context changed at write boundary")
