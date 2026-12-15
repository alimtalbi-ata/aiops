"""Only the new explicit negative recipe. Local loopback and real SQLite."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from dependency_cache_owner_bootstrap import reinject_completed_cache_fault
from dependency_cache_owner_verify import record_cache_owner_verify
from dependency_cache_owner_attempts import CacheOwnerAttempts
from dependency_component_archive import digest
from dependency_product_worker_campaign import parse_recipe_args, qualify
import test_dependency_cache_owner_verify as fixture


class NegativeRecipe(unittest.TestCase):
    setUp = fixture.CacheOwnerVerifyTest.setUp
    complete = fixture.CacheOwnerVerifyTest.complete

    def test_explicit_fixed_negative_cli(self):
        args = ["/state/owner.json","18114","18115"]
        self.assertEqual(parse_recipe_args(args+["--cache-policy-owner-not-recovered"])[2],
                         "cache-policy-owner-not-recovered")
        self.assertEqual(parse_recipe_args(args+["--cache-policy-owner-only"])[2],
                         "cache-policy-owner")
        with self.assertRaises(ValueError):
            parse_recipe_args(["/state/owner.json","18114","18116","--cache-policy-owner-not-recovered"])
        with patch.dict("os.environ",{"E32_OWNER_INTERNAL_LAB":"1","V3_CLIENT_SOURCE_SHA":"a"*40,
                                        "V3_LAB_TOKEN":"b"*64},clear=True), self.assertRaises(ValueError):
            qualify("/state/owner.json", (18114,18115),cache_not_recovered=True)

    def test_one_completed_attempt_then_real_unavailable_samples_and_durable_pin(self):
        pin = "f1f741a1-7683-4f30-9e23-455d858f691e"
        action = self.complete(temporal_run_id=pin)
        self.assertEqual(self.target.probe()["successes"],5)
        reinject_completed_cache_fault(self.adapter)
        phase = record_cache_owner_verify(self.adapter)
        v = phase["verification"]["record"]["verification"]
        self.assertEqual(phase["status"],"MEASURED")
        self.assertEqual(v["component_verdict"],"NOT_RECOVERED")
        self.assertEqual([v["measurements"][k]["successes"] for k in ("baseline","incident","after")],[5,0,0])
        self.assertTrue(all(s["status"]=="UNAVAILABLE" for s in v["measurements"]["after"]["samples"]))
        self.assertEqual(self.target.attempts,1)
        self.assertEqual(CacheOwnerAttempts(self.db).read_verified_pair(
            self.request["admission_id"],run_id=self.run["run_id"],
            incident_id=self.run["incident_id"],expected_action_sha256=digest(action),
            require_temporal_pin=True),(action,phase["verification"],pin))
        with self.assertRaises(ValueError):
            reinject_completed_cache_fault(self.adapter)

    def test_missing_or_expired_completion_cannot_reinject(self):
        with self.assertRaises(ValueError):
            reinject_completed_cache_fault(self.adapter)
        self.assertEqual(self.target.attempts,0)
        self.assertFalse(self.db.exists())
        self.complete()
        w = self.adapter._completed_action_witness
        self.adapter._completed_action_witness=replace(w,completed_ns=w.completed_ns-61*10**9)
        with self.assertRaises(ValueError):
            reinject_completed_cache_fault(self.adapter)
        self.assertEqual(self.target.probe()["successes"],5)
        self.assertEqual(self.target.attempts,1)
