"""Real Temporal history over fixture-only activity stubs; no authority or effect."""
import asyncio
from collections import Counter
import hashlib
import json
from datetime import timedelta

from temporalio import activity
from temporalio.client import WorkflowFailureError
from temporalio.common import RetryPolicy, WorkflowIDConflictPolicy, WorkflowIDReusePolicy
from temporalio.exceptions import ApplicationError, WorkflowAlreadyStartedError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from e33_verify_temporal_history import read_exact_history
from n8n_e33_temporal import ACTION, VERIFY, E33PrivateFixtureWorkflow, task_queue


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def make_args(key):
    return {"admission_id": "LAB-" + key*32, "review_id": "N8N-" + key*32,
            "admission_sha256": key*64, "plan_sha256": key*64}


async def main():
    seen = Counter()
    completed = {}

    @activity.defn(name=ACTION)
    async def inert_effect(args: dict) -> dict:
        info = activity.info()
        seen[info.workflow_id, "effect"] += 1
        require(info.attempt == 1, "unexpected retry")
        if args["admission_id"] == "LAB-" + "b"*32:
            raise ApplicationError("simulated failure, no action occurred")
        row = {"classification": "N8N_E33_LOCAL_FIXTURE_ACTION_ONLY",
               "status": "FIXTURE_ACTION_COMPLETED", "args": args,
               "binding": {"run_id": info.workflow_id, "workflow_id": info.workflow_id,
                           "plan_sha256": args["plan_sha256"], "lab_action": {"target_id": "c"*32}},
               "executed_on_host": False, "production_authorized": False,
               "worker_action_verified": False}
        completed[info.workflow_id] = row
        return row

    @activity.defn(name=VERIFY)
    async def inert_readback(admission_id: str) -> dict:
        info = activity.info()
        seen[info.workflow_id, "readback"] += 1
        return {"classification": "N8N_E33_LOCAL_PHYSICAL_READBACK_ONLY",
                "run_id": info.workflow_id, "admission_id": admission_id, "target_id": "c"*32,
                "action_sha256": sha(completed[info.workflow_id]), "state": "NOT_RECOVERED",
                "canonical_verify": False, "production_authorized": False}

    async with await asyncio.wait_for(WorkflowEnvironment.start_time_skipping(), timeout=45) as env:
        async def submit(run_id, key, queue):
            return await env.client.start_workflow(
                E33PrivateFixtureWorkflow.run, make_args(key), id=run_id, task_queue=queue,
                execution_timeout=timedelta(seconds=30), retry_policy=RetryPolicy(maximum_attempts=1),
                id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
                id_conflict_policy=WorkflowIDConflictPolicy.FAIL,
            )
        async def history(handle):
            h = await handle.fetch_history()
            return [e.activity_task_scheduled_event_attributes.activity_type.name
                    for e in h.events if e.HasField("activity_task_scheduled_event_attributes")]

        positive = "RUN-" + "A"*16
        async with Worker(env.client, task_queue=task_queue(positive), workflows=[E33PrivateFixtureWorkflow],
                          activities=[inert_effect, inert_readback]):
            handle = await submit(positive, "a", task_queue(positive))
            row = await asyncio.wait_for(handle.result(), timeout=35)
            require(row["readback"]["state"] == "NOT_RECOVERED"
                    and row["canonical_verify"] is False, "misleading recovery outcome")
            require(await history(handle) == [ACTION, VERIFY], "unexpected positive history")
            options = {"namespace": env.client.namespace, "run_id": positive,
                       "temporal_run_id": handle.first_execution_run_id, "args": make_args("a")}
            native = await read_exact_history(env.client, **options)
            require(native == row, "wrong terminal history")
            async def refused(client, **overrides):
                try:
                    await read_exact_history(client, **{**options, **overrides})
                except ValueError:
                    return
                raise RuntimeError("foreign or inconsistent history accepted")
            await refused(env.client, namespace="foreign")
            await refused(env.client, args=make_args("e"))
            from copy import deepcopy
            from types import SimpleNamespace
            pinned = env.client.get_workflow_handle(positive, run_id=handle.first_execution_run_id)
            records = (await pinned.fetch_history()).events
            def mutated_client(change):
                async def fetch_history_events(**kwargs):
                    for event in deepcopy(records):
                        change(event)
                        yield event
                return SimpleNamespace(namespace=env.client.namespace,
                    data_converter=env.client.data_converter,
                    get_workflow_handle=lambda *a, **k: SimpleNamespace(fetch_history_events=fetch_history_events))
            def retry(event):
                if event.HasField("activity_task_started_event_attributes"):
                    event.activity_task_started_event_attributes.attempt = 2
            def foreign_parent(event):
                if event.HasField("activity_task_completed_event_attributes"):
                    event.activity_task_completed_event_attributes.started_event_id = 1
            def new_run(event):
                if event.HasField("workflow_execution_completed_event_attributes"):
                    event.workflow_execution_completed_event_attributes.new_execution_run_id = options["temporal_run_id"]
            bad_terminal = await env.client.data_converter.encode_wrapper([{**row, "readback": {}}])
            def terminal_disagrees(event):
                if event.HasField("workflow_execution_completed_event_attributes"):
                    event.workflow_execution_completed_event_attributes.result.CopyFrom(bad_terminal)
            for change in (retry, foreign_parent, new_run, terminal_disagrees):
                await refused(mutated_client(change))
            try:
                await submit(positive, "a", task_queue(positive))
            except WorkflowAlreadyStartedError:
                pass
            else:
                raise RuntimeError("duplicate workflow was accepted")

        failed = "RUN-" + "B"*16
        async with Worker(env.client, task_queue=task_queue(failed), workflows=[E33PrivateFixtureWorkflow],
                          activities=[inert_effect, inert_readback]):
            handle = await submit(failed, "b", task_queue(failed))
            try:
                await asyncio.wait_for(handle.result(), timeout=35)
            except WorkflowFailureError:
                pass
            else:
                raise RuntimeError("failed effect accepted")
            require(await history(handle) == [ACTION], "failed effect scheduled readback or retried")
            await refused(env.client, run_id=failed, temporal_run_id=handle.first_execution_run_id,
                          args=make_args("b"))

        require(seen == Counter({(positive,"effect"):1, (positive,"readback"):1, (failed,"effect"):1}),
                "unexpected activity execution count")
    print(json.dumps({"scope": "REAL_TEMPORAL_WITH_INERT_ACTIVITY_STUBS_ONLY",
                      "positive_effect_attempts": 1, "positive_readback_attempts": 1,
                      "failed_effect_attempts": 1, "failed_readback_attempts": 0,
                      "duplicate_rejected": True, "approval_simulated": False,
                      "business_effects": 0, "history_join_verified": True,
                      "foreign_or_altered_history_rejected": 7, "canonical_verify": False,
                      "production_authorized": False, "result": "PASS"}, sort_keys=True))


if __name__ == "__main__":
    asyncio.run(main())
