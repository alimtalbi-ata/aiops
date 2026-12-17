import unittest
from copy import deepcopy
from unittest.mock import patch
from dependency_preaction import PreactionOwner,MAX_AGE_NS
from dependency_component_archive import digest
from lab_service_dependency_fixtures import DependencyFixture,KINDS,campaign

class PreactionTests(unittest.TestCase):
    def test_both_families_live(self):
        for kind in KINDS:
            with self.subTest(kind=kind),DependencyFixture(kind) as target:
                owner=PreactionOwner(target)
                with self.assertRaises(ValueError):owner.observe()
                target.inject()
                receipt=owner.observe()
                result=owner.read_for_review(receipt)
                self.assertEqual(result["fresh_probe"]["successes"],0)
                self.assertEqual(result["target_id"],target.target_id)
                self.assertEqual(target.attempts,0)
                self.assertFalse(result["action_authorized"])
                with self.assertRaises(ValueError):owner.observe()
                target.restore(target_id=target.target_id)
                with self.assertRaises(ValueError):owner.read_for_review(receipt)

    def test_foreign_archive_and_rehashed_mutation(self):
        for kind in KINDS:
            with DependencyFixture(kind) as a,DependencyFixture(kind) as b:
                x,y=PreactionOwner(a),PreactionOwner(b)
                a.inject();b.inject()
                receipt=x.observe()
                other=y.observe()
                with self.assertRaises(ValueError):x.read_for_review(other)
                with self.assertRaises(ValueError):x.read_for_review(campaign(kind))
                bad=deepcopy(receipt)
                bad["observation"]["action_authorized"]=True
                bad["observation_sha256"]=digest(bad["observation"])
                with self.assertRaises(ValueError):x.read_for_review(bad)
                self.assertEqual(x.read_for_review(receipt)["observation_sha256"],receipt["observation_sha256"])

    def test_expired_and_disappeared_fault(self):
        for kind in KINDS:
            with DependencyFixture(kind) as target:
                owner=PreactionOwner(target);target.inject();receipt=owner.observe()
                with patch("dependency_preaction.time.monotonic_ns",return_value=owner._fault_ns+MAX_AGE_NS+1):
                    with self.assertRaises(ValueError):owner.read_for_review(receipt)
                # Change proxy behavior without changing its state: the fresh probe must reject.
                if target.server is not None:
                    with target.server.state_lock:target.server.failed=False
                else:target.consumer_paused.clear()
                with self.assertRaises(ValueError):owner.read_for_review(receipt)

    def test_stale_baseline(self):
        with DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
            owner=PreactionOwner(target);target.inject()
            with patch("dependency_preaction.time.monotonic_ns",return_value=owner._baseline_ns+MAX_AGE_NS+1):
                with self.assertRaises(ValueError):owner.observe()
            self.assertEqual(target.attempts,0)

if __name__=="__main__":unittest.main()
