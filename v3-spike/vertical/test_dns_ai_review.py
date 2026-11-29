import unittest
from unittest.mock import patch
from dns_ai_review import review
from enterprise_context import digest
import test_dns_diagnostic as diagnostic

A={"endpoint":"http://127.0.0.1:18114/v1/chat/completions","model":"test-a"}
C={"endpoint":"http://127.0.0.1:18115/v1/chat/completions","model":"test-c"}
def fake(role,provider,context,timeout_seconds,*,domain):
    return {"candidate_id":"C001","evidence_ids":["E001","E002"],"verdict":"SELECT_CANDIDATE" if role=="ANALYST" else "AGREE_CANDIDATE"},{
        "role":role,"model":provider["model"],"prompt_version":"E29_V1","request_bytes":100,"request_count":1,"retry_count":0,
        "cost":None,"ttft_ms":None,"provider_identity_attested":False,"usage_source":"provider_reported",
        "prompt_tokens":10,"completion_tokens":5,"total_tokens":15,"latency_ms":1,"status":"RECEIVED"}
class DNSReviewTest(unittest.TestCase):
    def setUp(self):
        fixture=diagnostic.DNSDiagnosticTest();fixture.setUp();self.data=fixture.read()
    def test_agreement(self):
        with patch("dns_ai_review.call",side_effect=fake) as call:r=review(lambda:self.data,A,C)
        self.assertEqual(call.call_count,2);self.assertEqual(r["state"],"CANDIDATE_ONLY")
        self.assertFalse(r["action_authorized"]);self.assertEqual(r["root_cause"],"UNKNOWN")
    def test_abstention(self):
        self.data.update(state="UNKNOWN",candidate=None)
        self.data["diagnostic_sha256"]=digest({k:v for k,v in self.data.items() if k!="diagnostic_sha256"})
        with patch("dns_ai_review.call") as call:r=review(lambda:self.data,A,C)
        call.assert_not_called();self.assertEqual(r["state"],"UNKNOWN")
    def test_forged_evidence(self):
        def wrong(*args,**kwargs):
            o,r=fake(*args,**kwargs);o["evidence_ids"]=["E001","E999"];return o,r
        with patch("dns_ai_review.call",side_effect=wrong) as call:r=review(lambda:self.data,A,C)
        self.assertEqual(call.call_count,1);self.assertEqual(r["state"],"UNKNOWN")
        self.assertEqual(r["invocations"][0]["status"],"REJECTED")
    def test_critic_challenge(self):
        def challenge(*args,**kwargs):
            o,r=fake(*args,**kwargs)
            if args[0]=="CRITIC":o["verdict"]="CHALLENGE_CANDIDATE"
            return o,r
        with patch("dns_ai_review.call",side_effect=challenge):r=review(lambda:self.data,A,C)
        self.assertEqual(r["state"],"DISPUTED")
    def test_changed_context(self):
        changed={**self.data,"reason":"changed"}
        changed["diagnostic_sha256"]=digest({k:v for k,v in changed.items() if k!="diagnostic_sha256"})
        with patch("dns_ai_review.call",side_effect=fake),self.assertRaises(ValueError):
            review(iter([self.data,changed]).__next__,A,C)
if __name__=="__main__":unittest.main()
