"""Fresh, deployment-owned local proxy observations; never action authority.

Historical archive receipts are not accepted as pre-action input.
Reuse the existing E32 monotonic freshness ceiling, not a renewable lease.
"""
from copy import deepcopy
from threading import RLock
import time
from uuid import uuid4
from dependency_preaction import MAX_AGE_NS
from enterprise_proxy_archive import ROOTS
from lab_enterprise_component_proxies import EnterpriseProxy, KINDS, count, digest, require

DENIED={"action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}


class EnterprisePreactionOwner:
    """One already-started disposable target, owned by a trusted LAB controller."""
    def __init__(self,target):
        require(type(target) is EnterpriseProxy and target.state=="BASELINE","deployment-owned baseline required")
        self._target=target
        self._target_id=target.target_id
        self._kind=target.kind
        self._owner_id=uuid4().hex
        self._lock=RLock()
        start=time.monotonic_ns()
        self._baseline=deepcopy(target.probe())
        self._baseline_ns=time.monotonic_ns()
        count(self._baseline,"SUCCESS")
        require(0<=self._baseline_ns-start<=MAX_AGE_NS,"unbounded baseline")
        self._fault_ns=None
        self._receipt=None
        self._attempted=False
        self._review_started=False
        self._review_bundle=None
        self._publication_started=False

    def _live(self):
        require(self._target.target_id==self._target_id and self._target.kind==self._kind
                and self._target.state=="FAULT","live owned fault required")

    def _remaining(self):
        self._live()
        now=time.monotonic_ns()
        require(self._fault_ns is not None and 0<=now-self._fault_ns<MAX_AGE_NS,"expired observation")
        return MAX_AGE_NS-(now-self._fault_ns)

    def _fresh(self):
        self._remaining()
        probe=self._target.probe()
        self._remaining()
        count(probe,"UNAVAILABLE")
        require(all(s["elapsed_ns"]<=MAX_AGE_NS for s in probe["samples"]),"unbounded sample")
        return probe

    def observe(self):
        with self._lock:
            self._live()
            require(not self._attempted,"observation already attempted")
            self._attempted=True
            self._fault_ns=time.monotonic_ns()
            require(0<self._fault_ns-self._baseline_ns<=MAX_AGE_NS,"stale baseline")
            fault=self._fresh()
            body={"classification":"SYNTHETIC_ENTERPRISE_PROXY_PREACTION_ONLY",
                  "owner_id":self._owner_id,"target_id":self._target_id,"incident_type":self._kind,
                  "resource":ROOTS[self._kind],"measurement_classification":KINDS[self._kind],
                  "baseline":deepcopy(self._baseline),"incident":fault,
                  "baseline_to_incident_ns":self._fault_ns-self._baseline_ns,
                  "persisted_evidence":False,"vendor_connection":False,**DENIED}
            self._receipt={"observation":body,"observation_sha256":digest(body)}
            return deepcopy(self._receipt)

    def _check(self,receipt):
        require(type(receipt) is dict and self._receipt is not None
                and receipt==self._receipt and digest(receipt["observation"])==receipt["observation_sha256"],
                "foreign, historical or modified observation")

    def begin_review(self,receipt):
        """One review attempt per process-local owner, including failed attempts."""
        with self._lock:
            self._check(receipt)
            require(not self._review_started,"review already attempted")
            self._review_started=True
            return self.read_for_review(receipt)

    def _record_review(self,receipt,bundle):
        """Internal review completion only, not a public trust or authority API."""
        with self._lock:
            self._check(receipt)
            require(self._review_started and self._review_bundle is None,"review completion mismatch")
            self._remaining()
            self._review_bundle=deepcopy(bundle)
            return deepcopy(self._review_bundle)

    def begin_publication(self,receipt,bundle):
        """Consume one publication attempt for the exact completed live review."""
        with self._lock:
            self._check(receipt)
            require(self._review_bundle is not None and bundle==self._review_bundle
                    and not self._publication_started,"unowned review or repeated publication")
            self._publication_started=True
            return self.read_for_review(receipt)

    def read_for_review(self,receipt):
        with self._lock:
            self._check(receipt)
            probe=self._fresh()
            return {"classification":"SYNTHETIC_ENTERPRISE_PROXY_REVIEW_INPUT_ONLY",
                    "owner_id":self._owner_id,"target_id":self._target_id,"incident_type":self._kind,
                    "observation_sha256":self._receipt["observation_sha256"],"fresh_probe":probe,
                    "persisted_evidence":False,**DENIED}

    def review_timeout(self,receipt,requested_seconds):
        with self._lock:
            self._check(receipt)
            require(type(requested_seconds) is int and 1<=requested_seconds<=60,"invalid timeout")
            seconds=self._remaining()//1_000_000_000
            require(seconds>=1,"insufficient freshness budget")
            return min(requested_seconds,seconds)

    def admission_deadline(self,receipt):
        """Internal deadline only; no admission, no capability or renewal."""
        with self._lock:
            self.review_timeout(receipt,1)
            return self._fault_ns+MAX_AGE_NS
