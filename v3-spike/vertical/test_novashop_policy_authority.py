"""Focused private HTTP role contract; no physical replay."""
import json
import unittest
from policy.novashop_authority import PROFILE,ISSUE,CONSUME,READ,dispatch

class Authority(unittest.TestCase):
    def test_roles(self):
        env={"AIOPS_LAB_AUTONOMY_PROFILE":PROFILE,"V3_NOVASHOP_POLICY_ISSUER_TOKEN":"a"*64,
             "V3_NOVASHOP_POLICY_TOKEN":"b"*64,"V3_NOVASHOP_POLICY_CONTEXT_TOKEN":"c"*64,
             "V3_NOVASHOP_POLICY_OWNER_READ_TOKEN":"d"*64,"AIOPS_INTERNAL_TOKEN":"e"*64}
        aid="LAB-"+"1"*32; rid="RUN-"+"A"*16; review="NRI-"+"2"*32
        class Journal:
            used=None
            def issue(self,r):return {"admission_id":aid,"admission_sha256":"f"*64}
            def read(self,a):return {"record":{"binding":{"profile":PROFILE,"rule":PROFILE}},"admission_sha256":"f"*64,"consumed_at":self.used}
            def consume(self,**kw):
                if self.used:raise ValueError("used")
                self.used="2026-12-12T00:00:00+00:00";return {"execution_status":"NOT_EXECUTED"}
        j=Journal()
        def call(path,t,raw=b"",e=env):return dispatch(path,"Bearer "+t*64,raw,env=e,factory=lambda *a:j)
        body=json.dumps({"review_id":review}).encode()
        self.assertEqual(call(ISSUE,"a",body,{})[0],404)
        self.assertEqual(call(ISSUE,"b",body)[0],401)
        self.assertEqual(call(ISSUE,"a",b'{"review_id":"x","review_id":"y"}')[0],409)
        self.assertEqual(call(ISSUE,"a",body)[0],200)
        self.assertEqual(call(READ+aid,"d")[0],409)
        self.assertEqual(call(READ+aid,"b")[0],200)
        data=json.dumps({"admission_id":aid,"admission_sha256":"f"*64,"workflow_id":rid}).encode()
        self.assertEqual(call(CONSUME,"d",data)[0],401)
        self.assertEqual(call(CONSUME,"b",data)[0],200)
        self.assertEqual(call(READ+aid,"d")[0],200)
        self.assertEqual(call(CONSUME,"b",data)[0],409)
if __name__=="__main__":unittest.main()
