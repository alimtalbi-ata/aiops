"""Private E32 journal adapter: fixed LAB target only, no execution route."""
from copy import deepcopy
import time
from policy.lab_admission_journal import AdmissionJournal
from policy.lab_autonomy import matches, digest
from dependency_policy_preflight import prepare_admission_input
from dependency_component_archive import require

PROFILE="E32_DISPOSABLE_DEPENDENCY_LAB_V1"
SCOPES={
    "CACHE_CONNECTION_FAILURE":("RESTORE_LAB_CACHE_PROXY","NODE-CI-ENT-CACHE-PAY"),
    "BROKER_CONSUMER_FAILURE":("RESUME_LAB_BROKER_PROXY","NODE-CI-ENT-QUEUE-CRM"),
}


class DependencyAdmissionJournal(AdmissionJournal):
    """Reuse durable uniqueness and atomic consume; owner cannot be rebuilt from DB.

    No endpoint or Worker binding is installed. The owner and guarded publication
    are supplied by the deployment, not by an external request. The consumed
    record is NOT_EXECUTED and is not evidence of recovery.
    """
    def __init__(self,connect,*,ledger,owner,receipt,review_id,run_id,read_context,
                 publication_guard,enabled):
        from dependency_preaction import PreactionOwner
        from dependency_guarded_publication import GuardedReviewPublisher
        require(type(owner) is PreactionOwner and type(publication_guard) is GuardedReviewPublisher,
                "deployment owner and guard required")
        require(callable(enabled) and callable(read_context),"private deployment callbacks required")
        self._owner=owner
        self._receipt=deepcopy(receipt)
        self._review_id=review_id
        self._run_id=run_id
        self._read_context=read_context
        self._guard=publication_guard
        self._ledger=ledger
        super().__init__(connect,self._prepare,enabled)

    def _prepare(self,review_id):
        require(review_id==self._review_id,"foreign review")
        return prepare_admission_input(self._ledger,self._owner,self._receipt,review_id,
                                       self._run_id,self._read_context,
                                       publication_guard=self._guard,enabled=self._enabled())

    def _eligible(self,review_id):
        a=self._prepare(review_id)
        o=self._receipt["observation"]
        kind=o["incident_type"]
        action,resource=SCOPES[kind]
        require(o["resource"]==resource and a["target_id"]==o["target_id"],
                "foreign dependency scope")
        require(a["classification"]=="E32_PRIVATE_ADMISSION_INPUT_ONLY"
                and a["review_id"]==review_id and a["run_id"]==self._run_id
                and a["max_attempts"]==0 and a["action_authorized"] is False
                and a["production_authorized"] is False and a["operational_decision"]=="DENY",
                "invalid preparation")
        require(all(matches(a[k],r"[a-f0-9]{64}") for k in
                    ("binding_sha256","receipt_sha256","observation_sha256")),
                "invalid immutable hashes")
        binding={"review_id":review_id,"run_id":a["run_id"],"incident_id":a["incident_id"],
                 "workflow_id":a["run_id"],"plan_sha256":digest(a),
                 "context_sha256":a["binding_sha256"],"review_receipt_sha256":a["receipt_sha256"],
                 "observation_sha256":a["observation_sha256"],"deadline_monotonic_ns":a["deadline_monotonic_ns"],
                 "lab_action":{"action":action,"resource":resource,"target_id":a["target_id"]},
                 "rule":PROFILE,"profile":PROFILE,"incident_type":kind,"max_attempts":1}
        return binding

    def _check_commit_boundary(self,binding):
        deadline=self._owner.admission_deadline(self._receipt)
        require(self._enabled() is True and binding["profile"]==PROFILE
                and type(binding["deadline_monotonic_ns"]) is int
                and deadline==binding["deadline_monotonic_ns"]
                and time.monotonic_ns()<deadline,"expired or disabled dependency admission")
        # The database write lock may have waited since preflight. Observe the
        # physical fault again inside the transaction, not just its state flag.
        live=self._owner.read_for_review(self._receipt)
        require(live["target_id"]==binding["lab_action"]["target_id"]
                and live["observation_sha256"]==binding["observation_sha256"]
                and self._owner.admission_deadline(self._receipt)==deadline
                and self._enabled() is True
                and time.monotonic_ns()<deadline,"dependency changed at write boundary")
