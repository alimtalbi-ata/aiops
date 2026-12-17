import unittest
from unittest.mock import patch
from copy import deepcopy
from dependency_ai_review import review
from dependency_component_archive import ROOTS
from lab_service_dependency_fixtures import campaign
from test_dependency_verify_readback import context,RID
from enterprise_context import digest

A={"endpoint":"http://127.0.0.1:18114/v1/chat/completions","model":"test-a"}
C={"endpoint":"http://127.0.0.1:18115/v1/chat/completions","model":"test-c"}

def fake(role,provider,payload,timeout_seconds,*,domain):
    assert domain=="DEPENDENCY_ARCHIVE_V1"
    return {"candidate_id":"C001","evidence_ids":["E001","E002","E003"],"verdict":"SELECT_CANDIDATE" if role=="ANALYST" else "AGREE_CANDIDATE"},{
        "role":role,"model":provider["model"],"prompt_version":"E31_V1","request_bytes":100,"request_count":1,"retry_count":0,
        "cost":None,"ttft_ms":None,"provider_identity_attested":False,"usage_source":"provider_reported",
        "prompt_tokens":10,"completion_tokens":5,"total_tokens":15,"latency_ms":1,"status":"RECEIVED"}

class DependencyReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases=[context(campaign(k,restore=r)) for k in ROOTS for r in (True,False)]
    def test_four_measured_archives(self):
        for c in self.cases:
            with patch("dependency_ai_review.call",side_effect=fake) as calls:
                result=review(lambda _:deepcopy(c),RID,A,C)
            self.assertEqual(calls.call_count,2)
            self.assertEqual(result["state"],"OBSERVATION_SUPPORTED")
            self.assertEqual(result["analyst"]["evidence_ids"],sorted(x["evidence_id"] for x in c[1]["evidence"]))
            self.assertEqual(result["review_sha256"],digest({k:v for k,v in result.items() if k!="review_sha256"}))
            self.assertEqual(result["root_cause"],"UNKNOWN")
            for k in ("causality_established","action_authorized","worker_action_verified","learn_eligible","production_authorized"):
                self.assertIs(result[k],False)
    def test_abstention_and_bad_citations(self):
        for mode in ("abstain","foreign","duplicate"):
            def response(*args,**kwargs):
                o,r=fake(*args,**kwargs)
                if mode=="abstain":o={"candidate_id":None,"evidence_ids":[],"verdict":"ABSTAIN"}
                elif mode=="foreign":o["evidence_ids"][-1]="E999"
                else:o["evidence_ids"][-1]="E001"
                return o,r
            with patch("dependency_ai_review.call",side_effect=response) as calls:
                result=review(lambda _:deepcopy(self.cases[0]),RID,A,C)
            self.assertEqual(calls.call_count,1)
            self.assertEqual(result["state"],"UNKNOWN")
            self.assertIsNone(result["critic"])
    def test_disagreement(self):
        def response(*args,**kwargs):
            o,r=fake(*args,**kwargs)
            if args[0]=="CRITIC":o["verdict"]="CHALLENGE_CANDIDATE"
            return o,r
        with patch("dependency_ai_review.call",side_effect=response):
            result=review(lambda _:deepcopy(self.cases[0]),RID,A,C)
        self.assertEqual(result["state"],"DISPUTED")
        self.assertFalse(result["action_authorized"])
    def test_changed_archive_and_invalid_provider(self):
        c=deepcopy(self.cases[0]);reads=0
        def reader(_):
            nonlocal reads
            reads+=1
            if reads>=3:return deepcopy(self.cases[1])
            return deepcopy(c)
        with patch("dependency_ai_review.call",side_effect=fake),self.assertRaises(ValueError):
            review(reader,RID,A,C)
        with patch("dependency_ai_review.call") as calls,self.assertRaises(ValueError):
            review(lambda _:c,RID,A,A)
        calls.assert_not_called()

if __name__=="__main__":unittest.main()
