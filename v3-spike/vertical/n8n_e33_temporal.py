"""Private Temporal wiring for the disposable E33 proxy owner only.

No worker startup, HTTP route, dispatch registration or approval issuance.
A caller must opt in and supply a live N8nExecutionOwner with existing gates.
"""
import asyncio
from datetime import timedelta
import hashlib
import json
import re
from typing import TYPE_CHECKING

from temporalio import activity, workflow
from temporalio.common import RetryPolicy

if TYPE_CHECKING:
    from n8n_enterprise_execution_owner import N8nExecutionOwner

WORKFLOW = "AIOPS_V3_E33_PRIVATE_FIXTURE"
ACTION = "AIOPS_V3_E33_FIXTURE_EFFECT"
VERIFY = "AIOPS_V3_E33_FIXTURE_READBACK"
RUN = r"RUN-[A-F0-9]{16}"
ARG_PATTERNS = {
    "admission_id": r"LAB-[a-f0-9]{32}",
    "admission_sha256": r"[a-f0-9]{64}",
    "review_id": r"N8N-[a-f0-9]{32}",
    "plan_sha256": r"[a-f0-9]{64}",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def matches(raw, pattern):
    return type(raw) is str and re.fullmatch(pattern, raw) is not None


def task_queue(run_id):
    require(matches(run_id, RUN), "canonical LAB Run required")
    return "aiops-v3-e33-private-" + run_id.lower()


def validate_args(args):
    require(type(args) is dict and set(args) == set(ARG_PATTERNS)
            and all(matches(args[k], pattern) for k, pattern in ARG_PATTERNS.items()),
            "scoped admission arguments required")


def check_identity(info, run_id):
    require(info.workflow_id == run_id and info.task_queue == task_queue(run_id),
            "foreign E33 workflow or queue")


def validate_effect(result, run_id, args):
    require(type(result) is dict and result.get("classification") == "N8N_E33_LOCAL_FIXTURE_ACTION_ONLY"
            and result.get("status") == "FIXTURE_ACTION_COMPLETED"
            and result.get("args") == args and type(result.get("binding")) is dict
            and result["binding"].get("run_id") == run_id
            and result["binding"].get("workflow_id") == run_id
            and result["binding"].get("plan_sha256") == args["plan_sha256"]
            and result.get("executed_on_host") is False
            and result.get("production_authorized") is False
            and result.get("worker_action_verified") is False,
            "effect receipt not qualified for readback")


def validate_readback(row, result, run_id, args):
    sha = hashlib.sha256(json.dumps(result, sort_keys=True, separators=(",", ":"),
                                   allow_nan=False).encode()).hexdigest()
    require(type(row) is dict and row.get("classification") == "N8N_E33_LOCAL_PHYSICAL_READBACK_ONLY"
            and row.get("run_id") == run_id and row.get("admission_id") == args["admission_id"]
            and row.get("target_id") == result["binding"]["lab_action"]["target_id"]
            and row.get("action_sha256") == sha
            and row.get("state") in ("RECOVERED", "NOT_RECOVERED")
            and row.get("canonical_verify") is False
            and row.get("production_authorized") is False,
            "foreign or unqualified readback")


@workflow.defn(name=WORKFLOW)
class E33PrivateFixtureWorkflow:
    @workflow.run
    async def run(self, args: dict) -> dict:
        validate_args(args)
        info = workflow.info()
        run_id = info.workflow_id
        check_identity(info, run_id)
        # An ambiguous activity is never automatically repeated.
        options = dict(start_to_close_timeout=timedelta(seconds=15),
                       schedule_to_close_timeout=timedelta(seconds=20),
                       retry_policy=RetryPolicy(maximum_attempts=1))
        effect = await workflow.execute_activity(ACTION, args, **options)
        validate_effect(effect, run_id, args)
        readback = await workflow.execute_activity(VERIFY, args["admission_id"], **options)
        validate_readback(readback, effect, run_id, args)
        return {"classification": "N8N_E33_TEMPORAL_DISPOSABLE_FIXTURE_ONLY",
                "run_id": run_id, "effect": effect, "readback": readback,
                "canonical_verify": False, "production_authorized": False}


def bound_activities(owner: "N8nExecutionOwner", *, enabled=False):
    """Return private entry points only; production Worker remains unchanged."""
    require(enabled is True, "private fixture Temporal adapter disabled")
    from n8n_enterprise_execution_owner import N8nExecutionOwner
    require(type(owner) is N8nExecutionOwner, "live deployment-owned E33 owner required")
    run_id = owner.run_id
    task_queue(run_id)

    @activity.defn(name=ACTION)
    async def effect(args: dict) -> dict:
        info = activity.info()
        check_identity(info, run_id)
        require(info.attempt == 1, "an ambiguous effect must not be retried")
        validate_args(args)
        return await asyncio.to_thread(owner.execute, args, workflow_id=run_id)

    @activity.defn(name=VERIFY)
    async def readback(admission_id: str) -> dict:
        info = activity.info()
        check_identity(info, run_id)
        require(info.attempt == 1 and matches(admission_id, ARG_PATTERNS["admission_id"]),
                "invalid readback attempt")
        return await asyncio.to_thread(owner.verify_local, admission_id)

    return effect, readback
