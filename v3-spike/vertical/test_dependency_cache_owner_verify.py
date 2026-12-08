"""Verify the physical loopback fixture without issuing or replaying an action."""
from dataclasses import replace
from copy import deepcopy
import sqlite3
import unittest

from dependency_cache_owner_verify import measure_cache_owner, record_cache_owner_verify
from dependency_cache_owner_attempts import CacheOwnerAttempts
from dependency_cache_policy_owner import RESOURCE
from dependency_component_archive import digest
import test_dependency_cache_policy_owner as fixture


class CacheOwnerVerifyTest(unittest.TestCase):
    setUp = fixture.CachePolicyOwnerTest.setUp

    def complete(self, **fields):
        action = self.adapter.restore(self.request | fields)
        def context(_):
            return {"run":deepcopy(self.run),"production_authorized":False}, {
                "run_id":self.run["run_id"],"classification":"SYNTHETIC_LAB_CONTEXT",
                "production_authorized":False,"policy":"DENY","root":RESOURCE}
        self.adapter._context = context
        return action

    def measure(self, action):
        return measure_cache_owner(self.adapter,self.request["admission_id"],digest(action))

    def test_baseline_fault_and_recovery_from_live_probes_same_run(self):
        action = self.complete()
        v = self.measure(action)
        self.assertEqual(v["component_verdict"],"RECOVERED")
        self.assertEqual(v["run_id"],self.run["run_id"])
        self.assertEqual(v["action_receipt_sha256"],digest(action))
        self.assertEqual([v["measurements"][k]["successes"] for k in ("baseline","incident","after")],[5,0,5])
        self.assertFalse(v["worker_action_verified"])
        self.assertFalse(v["learn_eligible"])
        self.assertEqual(self.target.attempts,1)

    def test_completed_action_can_leave_proxy_unavailable(self):
        action = self.complete()
        with self.target.server.state_lock:
            self.target.server.failed = True
        v = self.measure(action)
        self.assertEqual(v["component_verdict"],"NOT_RECOVERED")
        self.assertEqual(v["measurements"]["after"]["successes"],0)
        self.assertEqual(self.target.attempts,1)

    def test_foreign_expired_or_reopened_action_has_no_live_verdict(self):
        action = self.complete()
        original = self.adapter._completed_action_witness
        with self.assertRaises(ValueError):
            measure_cache_owner(self.adapter,self.request["admission_id"],"0"*64)
        self.adapter._completed_action_witness = replace(original, completed_ns=original.completed_ns-61*10**9)
        with self.assertRaises(ValueError):
            self.measure(action)
        self.adapter._completed_action_witness = None
        self.assertEqual(self.adapter.read_completed(self.request["admission_id"]),action)
        with self.assertRaises(ValueError):
            self.measure(action)
        self.assertEqual(self.target.attempts,1)

    def test_changed_policy_or_context_during_probe_is_rejected(self):
        action = self.complete()
        original = self.adapter._context
        def drift():
            core,ctx=original(None)
            return core,ctx|{"root":"NODE-CI-OTHER"}
        orig_probe = self.target.probe
        for change in ("policy","core"):
            with self.subTest(change=change):
                def probe():
                    if change=="policy":
                        self.used["classification"]="E32_CACHE_POLICY_ISSUED_ONLY"
                    else:
                        self.adapter._context=lambda _:drift()
                    return orig_probe()
                self.target.probe=probe
                with self.assertRaises(ValueError):
                    self.measure(action)
                self.target.probe=orig_probe
                self.used["classification"]="LAB_POLICY_ADMISSION_CONSUMED"
                self.adapter._context=original
        self.assertEqual(self.target.attempts,1)

    def test_verify_record_reopens_without_fixture_and_detects_tampering(self):
        action = self.complete()
        self.assertEqual(record_cache_owner_verify(self.adapter)["status"],"MEASURED")
        aid = self.request["admission_id"]
        with self.assertRaises(ValueError):
            record_cache_owner_verify(self.adapter)
        self.adapter._completed_action_witness = None
        self.target.probe = lambda: self.fail("historical read must not probe")
        saved = CacheOwnerAttempts(self.db).read_verify(aid)
        self.assertEqual(saved["record"]["verification"]["action_receipt_sha256"],digest(action))
        self.assertEqual(saved["record_sha256"],digest(saved["record"]))
        self.assertEqual(self.target.attempts,1)
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE e32_cache_owner_verify SET payload='{}'")
        with self.assertRaises(ValueError):
            CacheOwnerAttempts(self.db).read_verify(aid)

    def test_verified_pair_reopens_same_snapshot_and_keeps_non_recovery(self):
        action = self.complete()
        with self.target.server.state_lock:
            self.target.server.failed = True
        saved = record_cache_owner_verify(self.adapter)["verification"]
        self.target.probe = lambda: self.fail("readback must not probe")
        reader = CacheOwnerAttempts(self.db)
        scope = {"run_id":self.run["run_id"],"incident_id":action["binding"]["incident_id"],
                 "expected_action_sha256":digest(action)}
        aid = self.request["admission_id"]
        self.assertEqual(reader.read_verified_pair(aid, **scope), (action, saved))
        with self.assertRaises(ValueError):
            reader.read_verified_pair(aid, **scope, require_temporal_pin=True)
        self.assertEqual(saved["record"]["verification"]["component_verdict"], "NOT_RECOVERED")
        self.assertEqual(self.target.attempts, 1)
        for changed in ({"run_id":"RUN-"+"0"*16}, {"incident_id":"INC-OTHER"},
                        {"expected_action_sha256":"0"*64}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                reader.read_verified_pair(aid, **(scope | changed))

    def test_verified_pair_refuses_missing_verify_and_changed_policy_binding(self):
        action = self.complete()
        aid = self.request["admission_id"]
        scope = {"run_id":self.run["run_id"],"incident_id":action["binding"]["incident_id"],
                 "expected_action_sha256":digest(action)}
        reader = CacheOwnerAttempts(self.db)
        with self.assertRaises(ValueError):
            reader.read_verified_pair(aid, **scope)
        record_cache_owner_verify(self.adapter)
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE e32_cache_owner_attempt SET policy_digest=?", ("0"*64,))
        with self.assertRaises(ValueError):
            reader.read_verified_pair(aid, **scope)

    def test_native_pin_survives_reopen_but_is_not_a_recovery_verdict(self):
        pin = "f1f741a1-7683-4f30-9e23-455d858f691e"
        action = self.complete(temporal_run_id=pin)
        aid = self.request["admission_id"]
        scope = {"run_id":self.run["run_id"],"incident_id":action["binding"]["incident_id"],
                 "expected_action_sha256":digest(action),"require_temporal_pin":True}
        with self.assertRaises(ValueError):
            CacheOwnerAttempts(self.db).read_verified_pair(aid, **scope)
        with self.target.server.state_lock:
            self.target.server.failed = True
        saved = record_cache_owner_verify(self.adapter)["verification"]
        self.target.probe = lambda: self.fail("readback must not probe")
        self.adapter._completed_action_witness = None
        self.assertNotIn("temporal_run_id",action)
        reader = CacheOwnerAttempts(self.db)
        self.assertEqual(reader.read_verified_pair(aid, **scope), (action, saved, pin))
        self.assertEqual(saved["record"]["verification"]["component_verdict"], "NOT_RECOVERED")
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE e32_cache_owner_temporal_pin SET temporal_run_id=?",
                       ("182741a1-7683-4f30-9e23-455d858f691e",))
        with self.assertRaises(ValueError):
            reader.read_verified_pair(aid, **scope)
        self.assertEqual(self.target.attempts,1)

    def test_no_completion_witness_creates_no_verify_record(self):
        self.assertEqual(record_cache_owner_verify(self.adapter),
                         {"status":"NO_COMPLETION_WITNESS","verification":None})
        self.assertFalse(self.db.exists())
