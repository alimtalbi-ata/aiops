import json
import unittest
from copy import deepcopy
from unittest.mock import Mock
from policy.lab_authority import checked_context,dispatch,ISSUE,CONSUME,PROFILE
from policy.lab_autonomy import digest
from test_lab_autonomy import admission,R,A,B,I

class AuthorityTest(unittest.TestCase):
    def setUp(self):
        self.env={"AIOPS_LAB_AUTONOMY_PROFILE":PROFILE,"V3_LAB_POLICY_ISSUER_TOKEN":"a"*64,
            "V3_LAB_POLICY_CONSUMER_TOKEN":"b"*64,"V3_LAB_POLICY_CONTEXT_TOKEN":"c"*64,"AIOPS_INTERNAL_TOKEN":"d"*64}
        self.factory=Mock()
        self.plan=admission()
        self.runs={}
        self.evidence={}
        for ref in self.plan["plan"]["observed_evidence"]:
            rid,inc=ref["run_id"],ref["incident_id"]
            self.runs[rid]={"run":{"run_id":rid,"incident_id":inc,"mode":"DEMO","scenario_id":"CI-INGEST","status":"CREATED"}}
            payload={"run_id":rid,"incident_id":inc,"resource":"NODE-CI-ROOT" if rid==A else "NODE-CI-ENT-APP-PAY"}
            ref["payload_hash"]=digest(payload)
            self.evidence[rid]={"items":[{"evidence_id":ref["evidence_id"],"payload":payload,"payload_hash":ref["payload_hash"],
                "source":"v3-synthetic-ingestion","provenance":{"run_id":rid,"synthetic":True}}]}
        p=self.plan["plan"]
        p["target_context_sha256"]=digest([I,A,[{k:e[k] for k in ("evidence_id","payload_hash")} for e in self.evidence[A]["items"]]])
        self.plan["plan_sha256"]=digest(p)
    def call(self,path=ISSUE,token="a"*64,body=None,env=None):
        return dispatch(path,"Bearer "+token,json.dumps({"review_id":R} if body is None else body).encode(),
                        env=self.env if env is None else env,factory=self.factory)
    def verify(self):
        return checked_context(self.plan,self.runs.__getitem__,self.evidence.__getitem__)
    def test_disabled_and_wrong_role(self):
        self.assertEqual(self.call(env={})[0],404)
        self.assertEqual(self.call(token="b"*64)[0],401)
        self.assertEqual(self.call(path=CONSUME)[0],401)
        self.factory.assert_not_called()
    def test_distinct_secrets_and_exact_body(self):
        self.assertEqual(self.call(env=dict(self.env,V3_LAB_POLICY_CONTEXT_TOKEN="a"*64))[0],503)
        self.assertEqual(self.call(body={"review_id":R,"plan":{}})[0],422)
        self.factory.assert_not_called()
    def test_issue_and_consume_dispatch(self):
        grant={"admission_id":"LAB-"+"e"*32,"admission_sha256":"f"*64}
        self.factory.return_value.issue.return_value=grant
        self.assertEqual(self.call(),(200,grant))
        self.factory.assert_called_with("c"*64,"d"*64)
        self.factory.return_value.issue.assert_called_once_with(R)
        args=dict(grant,workflow_id=A)
        self.factory.return_value.consume.return_value={"execution_status":"NOT_EXECUTED"}
        self.assertEqual(self.call(CONSUME,"b"*64,args),(200,{"execution_status":"NOT_EXECUTED"}))
        self.factory.return_value.consume.assert_called_once_with(**args)
    def test_canonical_recheck(self):
        self.assertEqual(self.verify(),self.plan)
        self.runs[B]["run"]["mode"]="LIVE"
        with self.assertRaises(ValueError):self.verify()
    def test_payload_tamper(self):
        self.evidence[B]["items"][0]["payload"]["resource"]="NODE-CI-OTHER"
        with self.assertRaises(ValueError):self.verify()
    def test_extra_evidence_and_context(self):
        original=deepcopy(self.evidence[A])
        self.evidence[A]["items"]*=2
        with self.assertRaises(ValueError):self.verify()
        self.evidence[A]=original
        self.plan["plan"]["target_context_sha256"]="0"*64
        self.plan["plan_sha256"]=digest(self.plan["plan"])
        with self.assertRaises(ValueError):self.verify()
if __name__=="__main__":unittest.main()
