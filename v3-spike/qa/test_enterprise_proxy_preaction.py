"""Real local proxy probes with deterministic time only for expiry tests."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from enterprise_proxy_preaction import EnterprisePreactionOwner,MAX_AGE_NS
from lab_enterprise_component_proxies import EnterpriseProxy,KINDS,campaign,count,digest


class EnterprisePreactionTests(unittest.TestCase):
    def test_three_live_faults_and_nonrenewable_deadline(self):
        for kind in KINDS:
            with self.subTest(kind=kind),EnterpriseProxy(kind) as target:
                owner=EnterprisePreactionOwner(target)
                target.inject()
                receipt=owner.observe()
                first=owner.admission_deadline(receipt)
                for _ in range(2):
                    read=owner.read_for_review(receipt)
                    self.assertEqual(count(read["fresh_probe"],"UNAVAILABLE"),0)
                    self.assertEqual(read["target_id"],target.target_id)
                    self.assertEqual(owner.admission_deadline(receipt),first)
                    self.assertGreaterEqual(owner.review_timeout(receipt,60),1)
                    self.assertLessEqual(owner.review_timeout(receipt,60),60)
                    self.assertIs(read["action_authorized"],False)
                    self.assertIs(read["persisted_evidence"],False)
                with self.assertRaises(ValueError):owner.observe()
                target.restore(target_id=target.target_id)
                with self.assertRaises(ValueError):owner.read_for_review(receipt)

    def test_foreign_rehashed_historical_and_changed_identity(self):
        for kind in KINDS:
            with EnterpriseProxy(kind) as a,EnterpriseProxy(kind) as b:
                one,two=EnterprisePreactionOwner(a),EnterprisePreactionOwner(b)
                a.inject();b.inject()
                original,foreign=one.observe(),two.observe()
                forged=deepcopy(original)
                forged["observation"]["target_id"]=b.target_id
                forged["observation_sha256"]=digest(forged["observation"])
                for bad in (foreign,forged,campaign(kind,recover=False),None):
                    with self.assertRaises(ValueError):one.read_for_review(bad)
                a.target_id=b.target_id
                with self.assertRaises(ValueError):one.read_for_review(original)

    def test_expiry_and_stale_baseline(self):
        for kind in KINDS:
            with EnterpriseProxy(kind) as target:
                owner=EnterprisePreactionOwner(target)
                target.inject()
                receipt=owner.observe()
                deadline=owner.admission_deadline(receipt)
                with patch("enterprise_proxy_preaction.time.monotonic_ns",return_value=deadline):
                    for op in (lambda:owner.read_for_review(receipt),lambda:owner.review_timeout(receipt,1),
                               lambda:owner.admission_deadline(receipt)):
                        with self.assertRaises(ValueError):op()
            with EnterpriseProxy(kind) as target:
                owner=EnterprisePreactionOwner(target)
                target.inject()
                with patch("enterprise_proxy_preaction.time.monotonic_ns",return_value=owner._baseline_ns+MAX_AGE_NS+1):
                    with self.assertRaises(ValueError):owner.observe()
                with self.assertRaises(ValueError):owner.observe()

    def test_invalid_budget_and_closed_target(self):
        with EnterpriseProxy("NAS_PROTOCOL_UNAVAILABLE") as target:
            owner=EnterprisePreactionOwner(target)
            with self.assertRaises(ValueError):owner.observe()
            target.inject()
            receipt=owner.observe()
            for value in (0,61,True,1.5):
                with self.assertRaises(ValueError):owner.review_timeout(receipt,value)
        with self.assertRaises(ValueError):owner.read_for_review(receipt)


if __name__=="__main__":
    unittest.main()
