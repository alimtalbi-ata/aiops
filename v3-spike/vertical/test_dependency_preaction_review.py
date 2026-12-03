import unittest
from unittest.mock import patch
from copy import deepcopy
from dependency_preaction import PreactionOwner,MAX_AGE_NS
from dependency_preaction_review import review
from dependency_component_archive import digest
from lab_service_dependency_fixtures import DependencyFixture,KINDS,campaign
from test_dependency_ai_review import A,C,fake as archived_fake

def fake(role,provider,payload,timeout_seconds,*,domain):
    if domain!="DEPENDENCY_PREACTION_V1":raise ValueError("wrong domain")
    answer,receipt=archived_fake(role,provider,payload,timeout_seconds,domain="DEPENDENCY_ARCHIVE_V1")
    answer["evidence_ids"]=["O001","O002","O003"]
    receipt["prompt_version"]="E32_V1"
    return answer,receipt

class PreactionReviewTests(unittest.TestCase):
    def test_two_live_families(self):
        for kind in KINDS:
            with self.subTest(kind=kind),DependencyFixture(kind) as target:
                owner=PreactionOwner(target);target.inject();obs=owner.observe()
                with patch("dependency_preaction_review.call",side_effect=fake) as calls:
                    out=review(owner,obs,A,C)
                self.assertEqual(calls.call_count,2)
                self.assertEqual(out["state"],"OBSERVATION_SUPPORTED")
                self.assertEqual(out["review_sha256"],digest({k:v for k,v in out.items() if k!="review_sha256"}))
                self.assertEqual(out["target_id"],target.target_id)
                self.assertEqual(out["observation_sha256"],obs["observation_sha256"])
                self.assertEqual(out["analyst"]["observation_aliases"],["O001","O002","O003"])
                for k in ("persisted_evidence","action_authorized","worker_action_verified","learn_eligible","production_authorized"):
                    self.assertIs(out[k],False)
                self.assertEqual(target.attempts,0)

    def test_abstain_foreign_duplicate_disagreement(self):
        with DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
            owner=PreactionOwner(target);target.inject();obs=owner.observe()
            for mode in ("abstain","foreign","duplicate","challenge"):
                def response(*args,**kw):
                    answer,inv=fake(*args,**kw)
                    if mode=="abstain":answer={"candidate_id":None,"evidence_ids":[],"verdict":"ABSTAIN"}
                    elif mode=="foreign":answer["evidence_ids"][-1]="E003"
                    elif mode=="duplicate":answer["evidence_ids"][-1]="O001"
                    elif args[0]=="CRITIC":answer["verdict"]="CHALLENGE_CANDIDATE"
                    return answer,inv
                with patch("dependency_preaction_review.call",side_effect=response) as calls:
                    out=review(owner,obs,A,C)
                self.assertEqual(calls.call_count,2 if mode=="challenge" else 1)
                self.assertEqual(out["state"],"DISPUTED" if mode=="challenge" else "UNKNOWN")
                self.assertFalse(out["action_authorized"])

    def test_fault_disappears_during_inference(self):
        for kind in KINDS:
            with DependencyFixture(kind) as target:
                owner=PreactionOwner(target);target.inject();obs=owner.observe()
                def response(*args,**kw):
                    out=fake(*args,**kw);target.restore(target_id=target.target_id);return out
                with patch("dependency_preaction_review.call",side_effect=response) as calls,self.assertRaises(ValueError):
                    review(owner,obs,A,C)
                self.assertEqual(calls.call_count,1)

    def test_wrong_input_never_calls_model(self):
        with DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
            owner=PreactionOwner(target);target.inject();obs=owner.observe()
            with patch("dependency_preaction_review.call") as calls:
                with self.assertRaises(ValueError):review(owner,campaign(target.kind),A,C)
                with self.assertRaises(ValueError):review(owner,obs,A,A)
                with patch("dependency_preaction.time.monotonic_ns",return_value=owner._fault_ns+MAX_AGE_NS+1):
                    with self.assertRaises(ValueError):review(owner,obs,A,C)
                calls.assert_not_called()

if __name__=="__main__":unittest.main()
