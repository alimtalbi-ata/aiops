"""Temporal contract tests with real SDK and fake fixture receipts; no server or effects."""
from hashlib import sha256
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import n8n_e33_temporal as m

RUN = "RUN-AAAAAAAAAAAAAAAA"
ARGS = {"admission_id": "LAB-" + "a"*32, "review_id": "N8N-" + "b"*32,
        "plan_sha256": "c"*64, "admission_sha256": "d"*64}
TARGET = "a"*32


def effect():
    return {"classification": "N8N_E33_LOCAL_FIXTURE_ACTION_ONLY", "status": "FIXTURE_ACTION_COMPLETED",
            "args": ARGS, "binding": {"run_id": RUN, "workflow_id": RUN,
                                      "plan_sha256": ARGS["plan_sha256"],
                                      "lab_action": {"target_id": TARGET}},
            "executed_on_host": False, "production_authorized": False, "worker_action_verified": False}


def readback(row, **changes):
    digest = sha256(json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    return {"classification": "N8N_E33_LOCAL_PHYSICAL_READBACK_ONLY", "run_id": RUN,
            "admission_id": ARGS["admission_id"], "target_id": TARGET,
            "action_sha256": digest, "state": "RECOVERED", "canonical_verify": False,
            "production_authorized": False, **changes}


class Contract(unittest.IsolatedAsyncioTestCase):
    async def test_same_run_effect_then_physical_readback_no_retry(self):
        row = effect()
        for state in ("RECOVERED", "NOT_RECOVERED"):
            with self.subTest(state=state), patch.object(m.workflow, "info", return_value=SimpleNamespace(
                    workflow_id=RUN, task_queue=m.task_queue(RUN))), patch.object(
                    m.workflow, "execute_activity", new=AsyncMock(side_effect=[row, readback(row, state=state)])) as execute:
                result = await m.E33PrivateFixtureWorkflow().run(ARGS)
                self.assertEqual(result["readback"]["state"], state)
                self.assertIs(result["canonical_verify"], False)
                self.assertEqual([x.args[0] for x in execute.await_args_list], [m.ACTION, m.VERIFY])
                self.assertTrue(all(x.kwargs["retry_policy"].maximum_attempts == 1 for x in execute.await_args_list))

    async def test_refuses_foreign_queue_or_unscoped_request_before_scheduling(self):
        for info, args in (
            (SimpleNamespace(workflow_id=RUN, task_queue="aiops-runner"), ARGS),
            (SimpleNamespace(workflow_id=RUN, task_queue=m.task_queue(RUN)), {**ARGS, "target": "other"}),
        ):
            with self.subTest(info=info), patch.object(m.workflow, "info", return_value=info), patch.object(
                    m.workflow, "execute_activity", new=AsyncMock()) as execute:
                with self.assertRaises(ValueError):
                    await m.E33PrivateFixtureWorkflow().run(args)
                execute.assert_not_awaited()

    async def test_missing_effect_or_ambiguous_completion_is_not_replayed(self):
        info = SimpleNamespace(workflow_id=RUN, task_queue=m.task_queue(RUN))
        for outcomes, error in (([TimeoutError("fixture")], TimeoutError), ([{}], ValueError)):
            with self.subTest(error=error), patch.object(m.workflow, "info", return_value=info), patch.object(
                    m.workflow, "execute_activity", new=AsyncMock(side_effect=outcomes)) as execute:
                with self.assertRaises(error):
                    await m.E33PrivateFixtureWorkflow().run(ARGS)
                self.assertEqual(execute.await_count, 1)

    def test_refuses_foreign_readback_and_disabled_default(self):
        row = effect()
        for change in ({"target_id": "b"*32}, {"action_sha256": "f"*64}, {"canonical_verify": True}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                m.validate_readback(readback(row, **change), row, RUN, ARGS)
        with self.assertRaises(ValueError):
            m.bound_activities(None)
