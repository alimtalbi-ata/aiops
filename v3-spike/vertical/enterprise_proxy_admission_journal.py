"""Private adapter of the existing single-use Policy journal.

No Worker activity or restoration method is installed here. Consumption is
NOT_EXECUTED and is never a recovery receipt. The live owner is not serializable.
"""
from copy import deepcopy
import time
from policy.lab_admission_journal import AdmissionJournal
from policy.lab_autonomy import digest
from ai_invocation_ledger import InvocationLedger
from enterprise_proxy_preaction import EnterprisePreactionOwner
from enterprise_proxy_guarded_publication import GuardedEnterpriseProxyPublisher
from enterprise_proxy_policy_preflight import prepare,PROFILE
from lab_enterprise_component_proxies import require


class EnterpriseProxyAdmissionJournal(AdmissionJournal):
    def __init__(self,connect,*,ledger,owner,receipt,review_id,run_id,read_context,publication_guard,enabled):
        require(type(owner) is EnterprisePreactionOwner and type(ledger) is InvocationLedger
                and type(publication_guard) is GuardedEnterpriseProxyPublisher and callable(read_context)
                and callable(connect) and callable(enabled),"private deployment boundary")
        self._ledger=ledger
        self._owner=owner
        self._receipt=deepcopy(receipt)
        self._review_id=review_id
        self._run_id=run_id
        self._read_context=read_context
        self._guard=publication_guard
        super().__init__(connect,self._prepare,enabled)

    def _prepare(self,review_id):
        require(review_id==self._review_id,"foreign review")
        return prepare(self._ledger,self._owner,self._receipt,review_id,self._run_id,
                       self._read_context,publication_guard=self._guard,enabled=self._enabled())

    def _eligible(self,review_id):
        a=self._prepare(review_id)
        return {"review_id":review_id,"run_id":a["run_id"],"incident_id":a["incident_id"],
                "workflow_id":a["run_id"],"plan_sha256":digest(a),"context_sha256":a["binding_sha256"],
                "review_receipt_sha256":a["receipt_sha256"],"observation_sha256":a["observation_sha256"],
                "owner_id":a["owner_id"],"deadline_monotonic_ns":a["deadline_monotonic_ns"],
                "lab_action":a["lab_action"],"rule":PROFILE,"profile":PROFILE,
                "incident_type":a["incident_type"],"max_attempts":1}

    def _check_commit_boundary(self,binding):
        require(self._enabled() is True and binding["profile"]==PROFILE,"admission disabled")
        # A writer may have waited on the database lock. Recheck the
        # independent witness and exact original live deadline under that lock.
        fresh=self._eligible(binding["review_id"])
        require(fresh==binding and self._enabled() is True
                and time.monotonic_ns()<binding["deadline_monotonic_ns"],"expired or changed admission")
