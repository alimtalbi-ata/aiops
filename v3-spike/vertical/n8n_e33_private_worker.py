"""One explicitly authorized E33 episode on a dedicated local Temporal LAB.

This adapter does not issue or decide an admission. It is not a standalone CLI,
does not register anything in the generic Worker, and never starts a real action
except through the existing disposable proxy owner.
"""
import asyncio
from copy import deepcopy
from datetime import timedelta
import re
import time

from temporalio.client import Client
from temporalio.common import RetryPolicy, WorkflowIDConflictPolicy, WorkflowIDReusePolicy
from temporalio.worker import Worker

from n8n_e33_temporal import E33PrivateFixtureWorkflow, bound_activities, require, task_queue, validate_args

NAMESPACE = "v3-e33-disposable-fixture"


class OutcomeUnconfirmed(RuntimeError):
    """The operator must read the journals or history; do not resubmit."""


def endpoint(port):
    require(type(port) is int and 1024 <= port <= 65535, "explicit local Temporal port required")
    return "127.0.0.1:" + str(port)


def authorize_existing(owner, args):
    from lab_enterprise_component_proxies import digest

    validate_args(args)
    plan = owner.preflight(args["review_id"])
    require(plan["run_id"] == owner.run_id and digest(plan) == args["plan_sha256"]
            and owner.enabled() is True, "live plan changed")
    auth = owner.approval.read_authorization(args["review_id"])
    require(type(auth) is dict and auth.get("classification") == "VERIFIED_N8N_LAB_AUTHORIZATION_ONLY"
            and auth.get("decision") == "APPROVED_LAB_ONLY"
            and auth.get("run_id") == owner.run_id and auth.get("review_id") == args["review_id"]
            and auth.get("plan_sha256") == args["plan_sha256"]
            and auth.get("production_authorized") is False
            and type(auth.get("authorization_sha256")) is str
            and re.fullmatch(r"[a-f0-9]{64}", auth["authorization_sha256"]) is not None,
            "named LAB approval is missing or changed")
    readback = owner.policy.read(args["admission_id"])
    binding = readback["record"]["binding"]
    require(readback["consumed_at"] is None and readback["admission_sha256"] == args["admission_sha256"]
            and binding["run_id"] == owner.run_id and binding["workflow_id"] == owner.run_id
            and binding["review_id"] == args["review_id"]
            and binding["plan_sha256"] == args["plan_sha256"]
            and binding["authorization_sha256"] == auth["authorization_sha256"]
            and binding["deadline_monotonic_ns"] == plan["deadline_monotonic_ns"]
            and time.monotonic_ns() < plan["deadline_monotonic_ns"],
            "existing Policy admission is unavailable")
    return plan


async def run_private_fixture(owner, args, *, temporal_port, enabled=False, persist_outcome=None):
    """Run only once; a timeout after attempting submission stays ambiguous."""
    require(enabled is True, "private fixture Worker disabled")
    require(persist_outcome is None or callable(persist_outcome), "invalid private outcome consumer")
    from n8n_enterprise_execution_owner import N8nExecutionOwner
    require(type(owner) is N8nExecutionOwner, "live deployment-owned E33 owner required")
    address = endpoint(temporal_port)
    queue = task_queue(owner.run_id)
    args = deepcopy(args)
    plan = await asyncio.to_thread(authorize_existing, owner, args)
    client = await asyncio.wait_for(Client.connect(address, namespace=NAMESPACE), timeout=5)
    activities = bound_activities(owner, enabled=True)
    async with Worker(client, task_queue=queue, workflows=[E33PrivateFixtureWorkflow],
                      activities=activities, max_concurrent_activities=1):
        fresh = await asyncio.to_thread(authorize_existing, owner, args)
        require(fresh == plan, "plan changed while starting Worker")
        try:
            handle = await client.start_workflow(
                E33PrivateFixtureWorkflow.run, args, id=owner.run_id, task_queue=queue,
                execution_timeout=timedelta(seconds=45), rpc_timeout=timedelta(seconds=5),
                retry_policy=RetryPolicy(maximum_attempts=1),
                id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
                id_conflict_policy=WorkflowIDConflictPolicy.FAIL,
            )
            result = await asyncio.wait_for(handle.result(), timeout=48)
        except Exception as error:
            raise OutcomeUnconfirmed("E33 outcome unconfirmed; read the existing Run and journals") from error
    require(type(result) is dict and result.get("classification") == "N8N_E33_TEMPORAL_DISPOSABLE_FIXTURE_ONLY"
            and result.get("run_id") == owner.run_id and result.get("canonical_verify") is False
            and result.get("production_authorized") is False, "foreign or unqualified E33 result")
    if persist_outcome is not None:
        # A failed persistence is not permission to submit a second action.
        # The consumer receives the trusted client and pinned execution ID.
        try:
            persisted = await persist_outcome(client, namespace=NAMESPACE,
                run_id=owner.run_id, temporal_run_id=handle.first_execution_run_id,
                args=deepcopy(args))
        except Exception as error:
            raise OutcomeUnconfirmed("E33 execution completed; persistence unconfirmed; reconcile existing journals only") from error
        return {"execution": result, "persisted_measurement": persisted,
                "canonical_verify": False, "production_authorized": False}
    return result
