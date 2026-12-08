"""One E32 cache recovery attempt via independent Policy and target owner.

The caller supplies fixed private readers. The owner must independently
check the persisted Policy receipt, and refresh its fault fence at the
effect. No retry; a failed action after consumption stays terminal.
"""
from copy import deepcopy

from worker.v3_autonomous_contract import (
    match, require, validate_dependency_plan, validate_dependency_consumption,
    validate_dependency_result,
)
from worker.v3_dependency_transport import validate_dependency_args

CACHE_KIND = "CACHE_CONNECTION_FAILURE"
OWNER_PREFIX = "/internal/e32-cache/"


TEMPORAL_RUN_ID = r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"


def execute_e32_policy_transport(rid, args, read_core, owner_request, policy_consume, *, temporal_run_id=None):
    require(temporal_run_id is None or match(temporal_run_id, TEMPORAL_RUN_ID))
    args = deepcopy(args)
    validate_dependency_args(args)
    require(match(rid, r"RUN-[A-F0-9]{16}") and all(callable(f) for f in
            (read_core, owner_request, policy_consume)))
    run = deepcopy(read_core(rid))
    require(run["run_id"] == rid)
    aid = args["admission_id"]
    plan = owner_request("GET", OWNER_PREFIX+"plan/"+aid, None)
    require(type(plan) is dict and set(plan) ==
            {"prepared", "incident_type", "admission_sha256"}
            and plan["incident_type"] == CACHE_KIND
            and plan["admission_sha256"] == args["admission_sha256"])
    prepared = deepcopy(plan["prepared"])
    validate_dependency_plan(run, args, prepared)
    require(read_core(rid) == run)

    consumed = policy_consume({
        "admission_id": aid, "admission_sha256": args["admission_sha256"],
        "workflow_id": rid,
    })
    validate_dependency_consumption(run, args, consumed, prepared, CACHE_KIND)
    require(read_core(rid) == run)
    # Pass identity, not a purported Policy receipt supplied by the Worker.
    # The owner must load the actual consumption record through its own role.
    body = {"workflow_id":rid, **args}
    if temporal_run_id is not None:
        body["temporal_run_id"] = temporal_run_id
    receipt = owner_request("POST", OWNER_PREFIX+"restore", body)
    stored = owner_request("GET", OWNER_PREFIX+"receipt/"+aid, None)
    validate_dependency_result(stored, run, args, consumed, prepared, CACHE_KIND)
    require(receipt == stored and read_core(rid) == run)
    return stored
