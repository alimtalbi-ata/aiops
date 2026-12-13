"""Read-only live NovaShop Redis preflight, not E32 admission or a Worker action.
No Docker commands, no persistence, no credential delegation, no production authority.
"""
import math
import time
from novashop_context import read_context
from novashop_lab import collect, fresh_records
from enterprise_context import digest

REDIS="NOVASHOP_REDIS_DOWN"
POSTGRES="NOVASHOP_POSTGRES_DOWN"

def read_redis_preflight(core_port,token,run_id,twin_port,evidence_port,prometheus_port=9090):
    """Require a new physical sample and the same verified incident at readback.

    Only suitable for the isolated source LAB; a result is advisory, never a grant.
    Historical observations are rejected even if the same dependency fails again.
    """
    begin=time.monotonic_ns()
    context=read_context(core_port,token,run_id,twin_port,evidence_port)
    original=context["historical_observation"]
    run=context["core"]["run"]
    if (context["classification"]!="NOVASHOP_READONLY_RUN_CONTEXT"
        or context["operational_decision"]!="DENY" or context["action_authorized"] is not False
        or context["production_authorized"] is not False or context["rca"]!="UNKNOWN"
        or run["run_id"]!=run_id or run["mode"]!="DEMO" or run["status"]!="CREATED"
        or original["scenario_id"]!=REDIS or len(context["evidence"])!=1):
        raise ValueError("unverified NovaShop Redis Run")
    fresh_records(original)
    db=collect(POSTGRES,prometheus_port)
    current=collect(REDIS,prometheus_port)
    if db["triggered"] is not False or db["value"]!=1:
        raise ValueError("PostgreSQL dependency not healthy")
    fresh_records(current)
    if (current["observed_at"]<original["observed_at"]
        or current["oldest_sample_at"]<=original["oldest_sample_at"]):
        raise ValueError("new independent Redis sample required")
    if read_context(core_port,token,run_id,twin_port,evidence_port)!=context:
        raise ValueError("canonical NovaShop context changed")
    now=time.time()
    elapsed=time.monotonic_ns()-begin
    if (not math.isfinite(now) or not 0<=elapsed<=20_000_000_000
        or not 0<=now-db["observed_at"]<=20 or not 0<=now-db["oldest_sample_at"]<=20):
        raise ValueError("expired dependency preflight")
    for item in (original,current):
        fresh_records(item,clock=lambda:now)
    return {"classification":"NOVASHOP_LIVE_REDIS_PREFLIGHT_READONLY",
            "run_id":run_id,"incident_id":run["incident_id"],
            "evidence":context["evidence"],"context_sha256":digest(context),
            "resource":current["resource"],"twin_root":context["potential_impact"]["twin_root"],
            "original":original,"fresh_redis":current,"postgres":db,
            "freshness_checked_at":now,"elapsed_ns":elapsed,
            "rca":"UNKNOWN","operational_decision":"DENY",
            "action_authorized":False,"production_authorized":False,
            "policy_admission_issued":False,"worker_executed":False,
            "verify_attested":False,"learn_eligible":False}
