import unittest
from copy import deepcopy
from unittest.mock import patch
from dependency_preaction import PreactionOwner, MAX_AGE_NS
from dependency_preaction_review import review_with_observations
from dependency_preaction_review_binding import bind_readback, owner_review_rows, review_rows
from dependency_component_archive import digest
from lab_service_dependency_fixtures import DependencyFixture, KINDS
from test_dependency_preaction_review import A, C, fake
from test_dependency_preaction_evidence import context
from test_dependency_verify_readback import RID, STAMP
from ingestion_demo import ingest
from recovery_verify import verify_component_archive

class ReviewBindingTests(unittest.TestCase):
    def make(self, target, mode="agree"):
        owner = PreactionOwner(target)
        target.inject()
        receipt = owner.observe()
        def response(*args, **kw):
            ans, inv = fake(*args, **kw)
            if mode == "abstain":
                ans = {"candidate_id":None,"evidence_ids":[],"verdict":"ABSTAIN"}
            if mode == "challenge" and args[0] == "CRITIC":
                ans["verdict"] = "CHALLENGE_CANDIDATE"
            return ans, inv
        with patch("dependency_preaction_review.call", side_effect=response):
            bundle = review_with_observations(owner, receipt, A, C)
        return owner, receipt, bundle

    def test_exact_three_evidence_both_families(self):
        for kind in KINDS:
            with self.subTest(kind=kind), DependencyFixture(kind) as target:
                owner, receipt, bundle = self.make(target)
                rows = owner_review_rows(owner, receipt, bundle, STAMP)
                self.assertEqual(len(rows), 3)
                self.assertEqual(ingest(rows)["incidents"], ingest(rows[::-1]+[rows[0]])["incidents"])
                c = context(rows)
                proof = bind_readback(lambda _: deepcopy(c), RID, bundle)
                self.assertEqual(proof["target_id"], target.target_id)
                self.assertEqual(proof["state"], "OBSERVATION_SUPPORTED")
                self.assertEqual(bundle["review"]["observation_aliases"]["O003"], digest(bundle["fresh_probe"]))
                by_id = {r["signal"]["event_id"]:r["evidence_id"] for r in c[1]["verified_signals"]}
                self.assertEqual([proof["bindings"][a]["evidence_id"] for a in ("O001","O002","O003")],
                                 [by_id[r["id"]] for r in rows])
                for k in ("review_persisted","live_freshness_attested","action_authorized",
                          "production_authorized","worker_action_verified","learn_eligible"):
                    self.assertIs(proof[k], False)
                self.assertEqual(target.attempts, 0)
                with self.assertRaises(ValueError):
                    verify_component_archive(lambda _:deepcopy(c), RID)

    def test_abstention_and_dispute_are_preserved(self):
        for mode, state in (("abstain","UNKNOWN"),("challenge","DISPUTED")):
            with DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
                owner, receipt, bundle = self.make(target, mode)
                rows = owner_review_rows(owner, receipt, bundle, STAMP)
                proof = bind_readback(lambda _:context(rows), RID, bundle)
                self.assertEqual(proof["state"], state)
                self.assertFalse(proof["action_authorized"])

    def test_mutations_and_cross_run(self):
        with DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
            owner, receipt, bundle = self.make(target)
            rows = owner_review_rows(owner, receipt, bundle, STAMP)
            for mutate in (
                lambda b:b["fresh_probe"]["samples"][0].update(elapsed_ns=1),
                lambda b:b["review"].update(action_authorized=True),
                lambda b:b["review"].update(state="DISPUTED"),
                lambda b:b["review"]["critic"].update(observation_aliases=["O001","O001","O003"]),
                lambda b:b["review"].update(target_id="0"*32),
                lambda b:b["review"]["invocations"][1].update(model=b["review"]["invocations"][0]["model"]),
            ):
                changed=deepcopy(bundle);mutate(changed)
                changed["review"]["review_sha256"]=digest({k:v for k,v in changed["review"].items() if k!="review_sha256"})
                with self.assertRaises(ValueError):
                    review_rows(receipt, changed, STAMP)
            c=context(rows)
            for mutate in (
                lambda c:c[0]["run"].update(run_id="RUN-0000000000000002"),
                lambda c:c[1]["verified_signals"][0]["signal"].update(sha256="0"*64),
                lambda c:c[1]["verified_signals"].pop(),
            ):
                bad=deepcopy(c);mutate(bad)
                with self.assertRaises(ValueError):
                    bind_readback(lambda _:bad,RID,bundle)

    def test_expired_owner_and_historical_readback(self):
        with DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
            owner, receipt, bundle = self.make(target)
            rows = owner_review_rows(owner, receipt, bundle, STAMP)
            with patch("dependency_preaction.time.monotonic_ns", return_value=owner._fault_ns+MAX_AGE_NS+1):
                with self.assertRaises(ValueError):
                    owner_review_rows(owner, receipt, bundle, STAMP)
            target.restore(target_id=target.target_id)
            with self.assertRaises(ValueError):
                owner_review_rows(owner, receipt, bundle, STAMP)
            self.assertFalse(bind_readback(lambda _:context(rows),RID,bundle)["live_freshness_attested"])

if __name__ == "__main__":
    unittest.main()
