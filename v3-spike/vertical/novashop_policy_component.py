"""Opt-in NovaShop LAB Policy component; no HTTP mount or Worker connection.

Trusted composition supplies private read-only readers, never caller JSON.
Uses the existing Policy single-use journal and its transaction boundary.
A component admission is not evidence of execution or production authority.
"""
from copy import deepcopy
import math
import re
import time
from policy.lab_admission_journal import AdmissionJournal
from enterprise_context import digest
from novashop_admission_contract import prepare_candidate, PROFILE, RESOURCE, ACTION
from novashop_redis_review import validate_redis_review
from novashop_lab import fresh_records
from novashop_revalidation import MAX_CONTINUITY_SECONDS

def binding_for(review_id, bundle, canonical, target, *, now):
    if (type(now) not in (int,float) or not math.isfinite(now)
        or not re.fullmatch(r"NRI-[a-f0-9]{32}",review_id)):
        raise ValueError("invalid NovaShop Policy evaluation")
    p,c,r,n=(bundle[k] for k in ("preflight","candidate","ledger","renewal"))
    if (prepare_candidate(p,c["target"],clock=lambda:p["freshness_checked_at"])!=c
        or digest(canonical)!=c["context_sha256"] or canonical["evidence"]!=c["evidence"]
        or canonical["historical_observation"]!=p["original"] or target!=c["target"]):
        raise ValueError("foreign NovaShop target or context")
    review=validate_redis_review(p,c,r["assessment"])
    expected_id="NRI-"+digest([c["run_id"],c["candidate_sha256"]])[:32]
    record={"classification":"NOVASHOP_E34_RETAINED_ADVISORY_LEDGER","review_id":expected_id,
            "run_id":c["run_id"],"preflight":p,"candidate":c,"assessment":review,"review_completed_at":r["review_completed_at"]}
    if (review_id!=expected_id or r["review_id"]!=review_id or r["receipt_sha256"]!=digest(record)
        or r["receipt_persisted"] is not True or r["live_freshness_attested"] is not False
        or r["action_authorized"] is not False or r["production_authorized"] is not False
        or r["operational_decision"]!="DENY" or review["state"]!="OBSERVATION_SUPPORTED"):
        raise ValueError("unverified persisted model agreement")
    if (n["classification"]!="NOVASHOP_REVALIDATED_OBSERVATIONS_READONLY"
        or n["run_id"]!=c["run_id"] or n["incident_id"]!=c["incident_id"]
        or n["initial_candidate_sha256"]!=c["candidate_sha256"]
        or n["initial_expires_at_unix"]!=c["expires_at_unix"]
        or n["context_sha256"]!=c["context_sha256"] or n["evidence"]!=c["evidence"] or n["target"]!=target
        or n["revalidation_sha256"]!=digest({k:v for k,v in n.items() if k!="revalidation_sha256"})
        or n["operational_decision"]!="DENY" or any(n[k] is not False for k in (
            "live_model_review_attested","policy_admission_issued","action_authorized",
            "production_authorized","worker_executed","verify_attested","learn_eligible"))
        or not 0<=now-n["checked_at"]<=20
        or not 0<=now-p["freshness_checked_at"]<=MAX_CONTINUITY_SECONDS):
        raise ValueError("unverified renewal binding")
    redis,db=n["fresh_redis"],n["postgres"]
    fresh_records(redis,clock=lambda:now)
    # The trusted owner's persisted completion time must precede both samples.
    completed=r["review_completed_at"]
    if bundle["review_completed_at"]!=completed:
        raise ValueError("foreign model completion timestamp")
    if (type(completed) not in (int,float) or not math.isfinite(completed)
        or not p["freshness_checked_at"]<=completed<=n["checked_at"]<=now
        or redis["scenario_id"]!="NOVASHOP_REDIS_DOWN" or redis["value"]!=0
        or db["scenario_id"]!="NOVASHOP_POSTGRES_DOWN" or db["resource"]!="novashop-postgres"
        or db["classification"]!="PROMETHEUS_LAB_OBSERVATION" or db["production_authorized"] is not False
        or db["value"]!=1 or db["triggered"] is not False
        or min(redis["oldest_sample_at"],db["oldest_sample_at"])<completed
        or redis["oldest_sample_at"]<=p["fresh_redis"]["oldest_sample_at"]
        or db["oldest_sample_at"]<=p["postgres"]["oldest_sample_at"]
        or not 0<=now-db["observed_at"]<=20 or not 0<=now-db["oldest_sample_at"]<=20
        or n["observations_expire_at_unix"]!=min(redis["oldest_sample_at"],db["oldest_sample_at"])+20
        or now>=n["observations_expire_at_unix"]):
        raise ValueError("expired or foreign post-model observations")
    return {"review_id":review_id,"run_id":c["run_id"],"incident_id":c["incident_id"],
            "workflow_id":c["run_id"],"plan_sha256":c["candidate_sha256"],
            "context_sha256":c["context_sha256"],"review_receipt_sha256":r["receipt_sha256"],
            "renewal_sha256":n["revalidation_sha256"],
            "observations_expire_at_unix":n["observations_expire_at_unix"],
            "lab_action":{"action":ACTION,"resource":RESOURCE,
                          "target_id":digest([target["service_id"],target["service_version"]])[:32]},
            "rule":PROFILE,"profile":PROFILE,"incident_type":"NOVASHOP_REDIS_DOWN","max_attempts":1}

class NovaShopAdmissionJournal(AdmissionJournal):
    """Component only. No runtime is enabled by construction without explicit opt-in."""
    def __init__(self,connect,load_bundle,read_canonical,read_target,*,enabled,clock=time.time):
        if not callable(enabled) or enabled() is not True or not all(callable(f) for f in (load_bundle,read_canonical,read_target,clock)):
            raise ValueError("NovaShop Policy component disabled")
        self._bundle=load_bundle
        self._canonical=read_canonical
        self._target=read_target
        self._clock=clock
        super().__init__(connect,None,enabled)

    def _eligible(self,review_id):
        if self._enabled() is not True: raise ValueError("NovaShop Policy component disabled")
        b=deepcopy(self._bundle(review_id))
        rid=b["candidate"]["run_id"]
        canonical=self._canonical(rid)
        target=self._target()
        result=binding_for(review_id,b,canonical,target,now=self._clock())
        if self._enabled() is not True: raise ValueError("NovaShop Policy component disabled")
        return result

    def _check_commit_boundary(self,binding):
        if self._eligible(binding["review_id"])!=binding:
            raise ValueError("NovaShop Policy context changed before commit")
