"""Observation-only review tests with explicit fixture transport."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from enterprise_proxy_ai_review import review
from enterprise_proxy_archive import archive_rows
from lab_enterprise_component_proxies import campaign, KINDS, digest
from ingestion_demo import ingest

RID="RUN-0000000000000001"
A={"endpoint":"http://127.0.0.1:18114/v1/chat/completions","model":"test-a"}
C={"endpoint":"http://127.0.0.1:18115/v1/chat/completions","model":"test-c"}


def context(receipt):
    i=ingest(archive_rows(receipt))["incidents"][0]
    rows=[{"evidence_id":"EVD-"+format(n+1,"016X"),"payload_hash":digest(s),"signal":s}
          for n,s in enumerate(i["evidence"])]
    refs=[{k:x[k] for k in ("evidence_id","payload_hash")} for x in rows]
    return ({"run":{"run_id":RID,"incident_id":"INC-CI-INGEST-"+"a"*32,"mode":"DEMO"},
             "production_authorized":False},
            {"classification":"SYNTHETIC_LAB_CONTEXT","run_id":RID,"root":i["resource"],
             "policy":"DENY","production_authorized":False,"evidence":refs,"verified_signals":rows})


def fake(role,provider,payload,timeout_seconds,*,domain):
    if domain!="ENTERPRISE_PROXY_ARCHIVE_V1":
        raise ValueError("wrong domain")
    return {"candidate_id":"C001","evidence_ids":["E001","E002","E003","E004"],
            "verdict":"SELECT_CANDIDATE" if role=="ANALYST" else "AGREE_CANDIDATE"},{
        "role":role,"model":provider["model"],"prompt_version":"E33_V1","request_bytes":100,
        "request_count":1,"retry_count":0,"cost":None,"ttft_ms":None,
        "provider_identity_attested":False,"usage_source":"provider_reported",
        "prompt_tokens":10,"completion_tokens":5,"total_tokens":15,"latency_ms":1,"status":"RECEIVED"}


class EnterpriseProxyAITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases=[context(campaign(k,recover=r)) for k in KINDS for r in (True,False)]

    def test_six_reviewed_archives(self):
        for c in self.cases:
            with patch("enterprise_proxy_ai_review.call",side_effect=fake) as calls:
                result=review(lambda _:deepcopy(c),RID,A,C)
            self.assertEqual(calls.call_count,2)
            self.assertEqual(result["state"],"OBSERVATION_SUPPORTED")
            self.assertEqual(result["analyst"]["evidence_ids"],sorted(x["evidence_id"] for x in c[1]["evidence"]))
            self.assertEqual(result["critic"]["evidence_ids"],result["analyst"]["evidence_ids"])
            self.assertEqual(result["review_sha256"],digest({k:v for k,v in result.items() if k!="review_sha256"}))
            for k in ("causality_established","action_authorized","worker_action_verified","learn_eligible","production_authorized","fresh_post_action_observation"):
                self.assertIs(result[k],False)

    def test_abstention_and_bad_citations(self):
        for mode in ("abstain","foreign","duplicate","missing"):
            def response(*args,**kwargs):
                o,r=fake(*args,**kwargs)
                if mode=="abstain":o={"candidate_id":None,"evidence_ids":[],"verdict":"ABSTAIN"}
                elif mode=="foreign":o["evidence_ids"][-1]="E999"
                elif mode=="duplicate":o["evidence_ids"][-1]="E001"
                else:o["evidence_ids"].pop()
                return o,r
            with patch("enterprise_proxy_ai_review.call",side_effect=response) as calls:
                result=review(lambda _:deepcopy(self.cases[0]),RID,A,C)
            self.assertEqual(calls.call_count,1)
            self.assertEqual(result["state"],"UNKNOWN")
            self.assertIsNone(result["critic"])

    def test_disagreement(self):
        def response(*args,**kwargs):
            o,r=fake(*args,**kwargs)
            if args[0]=="CRITIC":o["verdict"]="CHALLENGE_CANDIDATE"
            return o,r
        with patch("enterprise_proxy_ai_review.call",side_effect=response):
            result=review(lambda _:deepcopy(self.cases[0]),RID,A,C)
        self.assertEqual(result["state"],"DISPUTED")
        self.assertFalse(result["action_authorized"])

    def test_changed_archive_and_invalid_provider(self):
        reads=0
        def reader(_):
            nonlocal reads
            reads+=1
            return deepcopy(self.cases[0 if reads<=4 else 1])
        with patch("enterprise_proxy_ai_review.call",side_effect=fake) as calls,self.assertRaises(ValueError):
            review(reader,RID,A,C)
        self.assertEqual(calls.call_count,1)
        with patch("enterprise_proxy_ai_review.call") as calls,self.assertRaises(ValueError):
            review(lambda _:self.cases[0],RID,A,A)
        calls.assert_not_called()

    def test_wrong_scope_and_authority(self):
        for field in ("root","run_id","policy","production_authorized"):
            c=deepcopy(self.cases[0])
            c[1][field]={"root":"FOREIGN","run_id":"FOREIGN","policy":"ALLOW","production_authorized":True}[field]
            with patch("enterprise_proxy_ai_review.call") as calls,self.assertRaises(ValueError):
                review(lambda _:c,RID,A,C)
            calls.assert_not_called()


if __name__=="__main__":
    unittest.main()
