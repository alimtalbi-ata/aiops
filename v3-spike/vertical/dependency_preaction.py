"""Deployment-owned, bounded pre-action dependency observations. No admission or action."""
from copy import deepcopy
from threading import RLock
import time
from dependency_component_archive import ROOTS, digest, require
from lab_service_dependency_fixtures import DependencyFixture, KINDS, verify_component

MAX_AGE_NS=60_000_000_000

class PreactionOwner:
    """One local disposable fixture; no caller-provided probes, clock or endpoint."""
    def __init__(self,target):
        require(type(target) is DependencyFixture and target.state=="BASELINE" and target.attempts==0,
                "deployment-owned baseline required")
        self._target=target
        self._target_id=target.target_id
        self._kind=target.kind
        self._lock=RLock()
        self._baseline=deepcopy(target.probe())
        self._baseline_ns=time.monotonic_ns()
        require(self._baseline["successes"]==5,"healthy baseline required")
        self._receipt=None
        self._fault_ns=None

    def _live(self):
        target=self._target
        require(target.kind==self._kind and target.target_id==self._target_id
                and target.state=="FAULT" and target.attempts==0,"live unmodified fault required")

    def _fresh(self):
        self._live()
        now=time.monotonic_ns()
        require(self._fault_ns is not None and 0<=now-self._fault_ns<=MAX_AGE_NS,
                "expired observation")
        fault=self._target.probe()
        self._live()
        require(verify_component(self._kind,self._baseline,fault,fault)=="NOT_RECOVERED",
                "fault no longer observed")
        require(all(s["elapsed_ns"]<=MAX_AGE_NS for s in fault["samples"]),"unbounded probe")
        require(0<=time.monotonic_ns()-self._fault_ns<=MAX_AGE_NS,"expired observation")
        return fault

    def observe(self):
        with self._lock:
            self._live()
            require(self._receipt is None and self._fault_ns is None,"observation already attempted")
            self._fault_ns=time.monotonic_ns()
            require(0<self._fault_ns-self._baseline_ns<=MAX_AGE_NS,"stale baseline")
            fault=self._fresh()
            body={"classification":"SYNTHETIC_DEPENDENCY_PREACTION_ONLY",
                  "incident_type":self._kind,"measurement_classification":KINDS[self._kind],
                  "resource":ROOTS[self._kind],"target_id":self._target_id,
                  "baseline":deepcopy(self._baseline),"incident":fault,
                  "baseline_to_incident_ns":self._fault_ns-self._baseline_ns,
                  "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
            self._receipt={"observation":body,"observation_sha256":digest(body)}
            return deepcopy(self._receipt)

    def read_for_review(self,receipt):
        with self._lock:
            require(type(receipt) is dict and self._receipt is not None
                    and receipt==self._receipt and digest(receipt["observation"])==receipt["observation_sha256"],
                    "foreign or altered observation")
            fault=self._fresh()
            return {"classification":"SYNTHETIC_DEPENDENCY_REVIEW_INPUT_ONLY",
                    "incident_type":self._kind,"resource":ROOTS[self._kind],"target_id":self._target_id,
                    "observation_sha256":self._receipt["observation_sha256"],"fresh_probe":fault,
                    "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}

    def review_timeout(self,receipt,requested_seconds):
        """Cap the transport timeout to whole seconds remaining on this owner.

        This is a socket timeout, not a hard end-to-end deadline. The caller
        must still remeasure immediately after each model invocation.
        """
        with self._lock:
            require(type(requested_seconds) is int and 1<=requested_seconds<=60,
                    "invalid requested timeout")
            require(type(receipt) is dict and self._receipt is not None
                    and receipt==self._receipt and digest(receipt["observation"])==receipt["observation_sha256"],
                    "foreign or altered observation")
            self._live()
            now=time.monotonic_ns()
            require(self._fault_ns is not None and 0<=now-self._fault_ns<=MAX_AGE_NS,
                    "expired observation")
            remaining=(MAX_AGE_NS-(now-self._fault_ns))//1_000_000_000
            require(remaining>=1,"insufficient freshness budget")
            return min(requested_seconds,remaining)

    def admission_deadline(self,receipt):
        """Return the original process-local deadline, never a renewed lease.

        Internal admission preparation only. A restarted owner cannot reuse
        another owner's receipt. The actual admission/Worker must independently
        enforce this deadline and current target ownership.
        """
        with self._lock:
            self.review_timeout(receipt,1)
            return self._fault_ns+MAX_AGE_NS
