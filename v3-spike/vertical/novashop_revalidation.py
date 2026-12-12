"""Read-only renewal of observations after a bounded advisory delay.
Not a live AI attestation, Policy admission, Worker transport or executable plan.
The original candidate is never extended or replaced.
"""
from copy import deepcopy
import math
import time
from enterprise_context import digest
from novashop_admission_contract import prepare_candidate
from novashop_context import read_context
from novashop_lab import collect, fresh_records

MAX_CONTINUITY_SECONDS=120  # LAB experiment bound, not an action TTL.


def revalidate_after_delay(initial_preflight,initial_candidate,read_target,
                           core_port,token,twin_port,evidence_port,prometheus_port=9090,
                           *,clock=time.time,monotonic_ns=time.monotonic_ns):
    """Trusted owner composition only; never accepts a caller's fresh metric.
    A historical initial receipt supplies identity, not current freshness.
    No assertion that a model was run or an action was authorized.
    """
    begin=monotonic_ns()
    started=clock()
    p=deepcopy(initial_preflight)
    prior=deepcopy(initial_candidate)
    if not callable(read_target) or type(started) not in (int,float) or not math.isfinite(started):
        raise ValueError("invalid revalidation owner")
    if (prepare_candidate(p,prior["target"],clock=lambda:p["freshness_checked_at"])!=prior
        or not 0<=started-p["freshness_checked_at"]<=MAX_CONTINUITY_SECONDS):
        raise ValueError("invalid or expired continuity binding")
    if read_target()!=prior["target"]:
        raise ValueError("Redis service incarnation changed")
    rid=prior["run_id"]
    context=read_context(core_port,token,rid,twin_port,evidence_port)
    if (digest(context)!=prior["context_sha256"] or context["historical_observation"]!=p["original"]
        or context["evidence"]!=prior["evidence"]):
        raise ValueError("canonical incident changed")
    db=collect("NOVASHOP_POSTGRES_DOWN",prometheus_port)
    redis=collect("NOVASHOP_REDIS_DOWN",prometheus_port)
    if (db["scenario_id"]!="NOVASHOP_POSTGRES_DOWN" or db["resource"]!="novashop-postgres"
        or db["value"]!=1 or db["triggered"] is not False or db["production_authorized"] is not False
        or redis["scenario_id"]!="NOVASHOP_REDIS_DOWN" or redis["value"]!=0
        or db["oldest_sample_at"]<=p["postgres"]["oldest_sample_at"]
        or redis["oldest_sample_at"]<=p["fresh_redis"]["oldest_sample_at"]
        or min(db["observed_at"],redis["observed_at"])<int(started)):
        raise ValueError("fresh independent dependency checks required")
    if read_context(core_port,token,rid,twin_port,evidence_port)!=context:
        raise ValueError("canonical incident changed during renewal")
    if read_target()!=prior["target"]:
        raise ValueError("Redis service incarnation changed during renewal")
    now=clock()
    elapsed=monotonic_ns()-begin
    if (type(now) not in (int,float) or not math.isfinite(now)
        or not 0<=now-started<=20 or not 0<=elapsed<=20_000_000_000
        or not 0<=now-p["freshness_checked_at"]<=MAX_CONTINUITY_SECONDS
        or not 0<=now-db["observed_at"]<=20 or not 0<=now-db["oldest_sample_at"]<=20):
        raise ValueError("renewed observations expired")
    fresh_records(redis,clock=lambda:now)
    body={"classification":"NOVASHOP_REVALIDATED_OBSERVATIONS_READONLY",
          "run_id":rid,"incident_id":prior["incident_id"],"evidence":prior["evidence"],
          "initial_candidate_sha256":prior["candidate_sha256"],
          "initial_expires_at_unix":prior["expires_at_unix"],
          "context_sha256":prior["context_sha256"],"target":prior["target"],
          "fresh_redis":redis,"postgres":db,"checked_at":now,"elapsed_ns":elapsed,
          "observations_expire_at_unix":min(redis["oldest_sample_at"],db["oldest_sample_at"])+20,
          "live_model_review_attested":False,"policy_admission_issued":False,
          "action_authorized":False,"production_authorized":False,"operational_decision":"DENY",
          "worker_executed":False,"verify_attested":False,"learn_eligible":False}
    return {**body,"revalidation_sha256":digest(body)}
