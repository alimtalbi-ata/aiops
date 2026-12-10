"""Use the real SDK types with fake LAB credentials, owner and service responses."""
from contextlib import contextmanager
import hashlib
import json
import sys
import time
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import n8n_e33_private_worker as m
from temporalio.common import WorkflowIDConflictPolicy, WorkflowIDReusePolicy

RUN = "RUN-AAAAAAAAAAAAAAAA"
REVIEW = "N8N-" + "a"*32
ADMISSION = "LAB-" + "b"*32

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

class Owner:
    def __init__(self):
        self.run_id = RUN
        self.enabled = lambda: True
        self.plan = {"run_id": RUN, "deadline_monotonic_ns": time.monotonic_ns() + 10**10}
        encoded = digest(self.plan)
        self.args = {"review_id": REVIEW, "admission_id": ADMISSION,
                     "admission_sha256": "c"*64, "plan_sha256": encoded}
        self.approval = SimpleNamespace(read_authorization=Mock(return_value={
            "classification": "VERIFIED_N8N_LAB_AUTHORIZATION_ONLY", "decision": "APPROVED_LAB_ONLY",
            "run_id": RUN, "review_id": REVIEW, "plan_sha256": encoded,
            "production_authorized": False, "authorization_sha256": "d"*64,
        }))
        self.policy = SimpleNamespace(read=Mock(return_value={
            "consumed_at": None, "admission_sha256": "c"*64,
            "record": {"binding": {"run_id": RUN, "workflow_id": RUN, "review_id": REVIEW,
                                  "plan_sha256": encoded, "authorization_sha256": "d"*64,
                                  "deadline_monotonic_ns": self.plan["deadline_monotonic_ns"]}},
        }))

    def preflight(self, _):
        return dict(self.plan)


@contextmanager
def fixtures():
    own = ModuleType("n8n_enterprise_execution_owner")
    own.N8nExecutionOwner = Owner
    proxies = ModuleType("lab_enterprise_component_proxies")
    proxies.digest = digest
    with patch.dict(sys.modules, {own.__name__: own, proxies.__name__: proxies}):
        yield


class PrivateWorker(unittest.IsolatedAsyncioTestCase):
    async def test_declined_or_consumed_never_connects(self):
        for fault in ("declined", "consumed", "disabled"):
            owner = Owner()
            if fault == "declined":
                owner.approval.read_authorization.return_value["decision"] = "DENY"
            if fault == "consumed":
                owner.policy.read.return_value["consumed_at"] = "already"
            with self.subTest(fault=fault), fixtures(), patch.object(m.Client, "connect", new=AsyncMock()) as conn:
                with self.assertRaises(ValueError):
                    await m.run_private_fixture(owner, owner.args, temporal_port=7233, enabled=fault!="disabled")
                conn.assert_not_awaited()

    async def test_submission_is_same_run_only_and_never_retried(self):
        for ambiguous in (False, True):
            owner = Owner()
            result = {"classification": "N8N_E33_TEMPORAL_DISPOSABLE_FIXTURE_ONLY", "run_id": RUN,
                      "canonical_verify": False, "production_authorized": False}
            handle = SimpleNamespace(result=AsyncMock(return_value=result))
            if ambiguous:
                handle.result.side_effect = TimeoutError("simulated")
            client = SimpleNamespace(start_workflow=AsyncMock(return_value=handle))
            worker = AsyncMock()
            with self.subTest(ambiguous=ambiguous), fixtures(), patch.object(
                    m, "bound_activities", return_value=()), patch.object(m, "Worker", return_value=worker), patch.object(
                    m.Client, "connect", new=AsyncMock(return_value=client)) as conn:
                if ambiguous:
                    with self.assertRaises(m.OutcomeUnconfirmed):
                        await m.run_private_fixture(owner, owner.args, temporal_port=17233, enabled=True)
                else:
                    self.assertEqual(await m.run_private_fixture(
                        owner, owner.args, temporal_port=17233, enabled=True), result)
                conn.assert_awaited_once_with("127.0.0.1:17233", namespace=m.NAMESPACE)
                client.start_workflow.assert_awaited_once()
                kw = client.start_workflow.await_args.kwargs
                self.assertEqual(kw["id"], RUN)
                self.assertEqual(kw["task_queue"], m.task_queue(RUN))
                self.assertEqual(kw["id_reuse_policy"], WorkflowIDReusePolicy.REJECT_DUPLICATE)
                self.assertEqual(kw["id_conflict_policy"], WorkflowIDConflictPolicy.FAIL)
                self.assertEqual(kw["retry_policy"].maximum_attempts, 1)
                self.assertEqual(owner.approval.read_authorization.call_count, 2)
