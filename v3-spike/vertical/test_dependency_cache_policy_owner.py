"""Real loopback cache and SQLite; Core, guarded evidence and Policy read are test inputs."""
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dependency_cache_owner_attempts import CacheOwnerAttempts
from dependency_cache_policy_owner import CachePolicyOwner, CACHE, RESOURCE
from dependency_component_archive import digest
from dependency_preaction import PreactionOwner
from lab_service_dependency_fixtures import DependencyFixture
from worker.v3_autonomous_contract import DEPENDENCY_PROFILE, DEPENDENCY_SCOPES


class CachePolicyOwnerTest(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.target = stack.enter_context(DependencyFixture(CACHE))
        self.owner = PreactionOwner(self.target)
        self.target.inject()
        receipt = self.owner.observe()
        self.run = dict(run_id="RUN-"+"A"*16, incident_id="INC-CI-INGEST-"+"2"*32,
                        mode="DEMO", scenario_id="CI-INGEST", status="CREATED")
        rid = self.run["run_id"]
        review = "PAI-"+"a"*32
        target_id = self.target.target_id
        self.prepared = dict(classification="E32_PRIVATE_ADMISSION_INPUT_ONLY",
            review_id=review, run_id=rid, incident_id=self.run["incident_id"], target_id=target_id,
            binding_sha256="b"*64, receipt_sha256="c"*64,
            observation_sha256=receipt["observation_sha256"],
            deadline_monotonic_ns=self.owner.admission_deadline(receipt), max_attempts=0,
            action_authorized=False, production_authorized=False, operational_decision="DENY")
        self.request = dict(admission_id="LAB-"+"d"*32, admission_sha256="e"*64,
                            workflow_id=rid, review_id=review, plan_sha256=digest(self.prepared))
        action, resource = DEPENDENCY_SCOPES[CACHE]
        self.assertEqual(resource, RESOURCE)
        binding = dict(review_id=review, run_id=rid, incident_id=self.run["incident_id"],
            workflow_id=rid, plan_sha256=self.request["plan_sha256"],
            context_sha256=self.prepared["binding_sha256"],
            review_receipt_sha256=self.prepared["receipt_sha256"],
            observation_sha256=self.prepared["observation_sha256"],
            deadline_monotonic_ns=self.prepared["deadline_monotonic_ns"],
            lab_action=dict(action=action, resource=resource, target_id=target_id),
            rule=DEPENDENCY_PROFILE, profile=DEPENDENCY_PROFILE, incident_type=CACHE, max_attempts=1)
        self.used = dict(classification="LAB_POLICY_ADMISSION_CONSUMED",
            admission_id=self.request["admission_id"], admission_sha256=self.request["admission_sha256"],
            binding=binding, consumed_at=datetime.now(timezone.utc).isoformat(),
            execution_status="NOT_EXECUTED", production_authorized=False,
            operational_decision="DENY", executed_on_host=False)
        self.db = Path(stack.enter_context(TemporaryDirectory())) / "owner.db"
        self.attempts = CacheOwnerAttempts(lambda: sqlite3.connect(self.db))
        self.enabled = True
        self.context_calls = 0
        self.alter_core = False
        def read_context(_):
            self.context_calls += 1
            r = deepcopy(self.run)
            if self.alter_core and self.context_calls > 1:
                r["status"] = "FOREIGN"
            return {"run":r, "production_authorized":False}, None
        self.adapter = CachePolicyOwner(owner=self.owner, ledger=None, receipt=receipt,
            review_id=review, run_id=rid, read_context=read_context, publication_guard=None,
            read_policy=lambda _:deepcopy(self.used), attempts=self.attempts, enabled=lambda:self.enabled)
        self.before_effect = lambda: None
        self.read_count = 0
        def readback(*args, **kwargs):
            self.read_count += 1
            if self.read_count == 2:
                self.before_effect()
            return {"prepared":deepcopy(self.prepared), "snapshot":{}}
        stack.enter_context(patch("dependency_cache_policy_owner.guarded_readback_bundle", readback))

    def test_consumed_policy_restores_only_lab_cache_and_persists_receipt(self):
        self.assertEqual(self.target.probe()["successes"], 0)
        done = self.adapter.restore(self.request)
        self.assertEqual(self.target.probe()["successes"], 5)
        self.assertEqual(self.target.attempts, 1)
        self.assertEqual(self.adapter.read_completed(self.request["admission_id"]), done)
        self.assertFalse(done["worker_action_verified"])
        self.assertFalse(done["learn_eligible"])

    def test_pending_consumption_and_foreign_workflow_cannot_reserve(self):
        self.used["classification"] = "E32_CACHE_POLICY_ISSUED_ONLY"
        with self.assertRaises(ValueError):
            self.adapter.restore(self.request)
        with self.assertRaises(ValueError):
            self.adapter.restore(dict(self.request, workflow_id="RUN-"+"B"*16))
        self.assertFalse(self.db.exists())
        self.assertEqual(self.target.attempts, 0)

    def test_fault_disappearance_after_reservation_stays_terminal(self):
        def disappearance():
            with self.target.server.state_lock:
                self.target.server.failed = False
        self.before_effect = disappearance
        with self.assertRaises(ValueError):
            self.adapter.restore(self.request)
        with self.target.server.state_lock:
            self.target.server.failed = True
        with self.assertRaises(ValueError):
            self.adapter.restore(self.request)
        with self.assertRaises(ValueError):
            self.adapter.read_completed(self.request["admission_id"])
        self.assertEqual(self.target.attempts, 0)

    def test_mutated_core_run_after_reservation_cannot_restore(self):
        self.alter_core = True
        with self.assertRaises(ValueError):
            self.adapter.restore(self.request)
        self.alter_core = False
        with self.assertRaises(ValueError):
            self.adapter.restore(self.request)
        self.assertEqual(self.target.attempts, 0)
