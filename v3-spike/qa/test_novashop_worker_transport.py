"""Use existing admission/effect fixtures to verify the Worker transport."""
import copy
import unittest
from unittest.mock import patch
from test_novashop_s3_admission import AdmissionTests
from novashop_s3_effect import execute_once,read_effect
from worker.v3_novashop_transport import execute_transport

class TransportTests(unittest.TestCase):
    def setUp(self):
        self.fixture=AdmissionTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.j=self.fixture.journal;self.run=self.fixture.snapshot["run"];a=self.fixture.issue()
        b=self.j.read(a["admission_id"])["record"]["binding"]
        self.args={**a,"review_id":b["review_id"],"plan_sha256":b["plan_sha256"]}
        self.after=dict(b["target"],replicas=1,service_version=b["target"]["service_version"]+1,spec_sha256="f"*64)
        self.calls=[]
    def request(self,method,path,body):
        self.calls.append((method,path))
        aid=self.args["admission_id"]
        if method=="POST":
            self.assertEqual(body,{"workflow_id":self.run["run_id"],**self.args})
            return execute_once(self.j,self.args,execution_enabled=lambda:True)
        if path.endswith("/receipt/"+aid):return read_effect(self.j,aid)
        return self.j.read(aid)
    def execute(self,transport=None):
        return execute_transport(self.run["run_id"],self.args,lambda _:copy.deepcopy(self.run),transport or self.request)
    def test_exact_effect(self):
        with patch("novashop_s3_effect.update_once",return_value=self.after) as effect:
            r=self.execute()
            self.assertEqual(r["after_target"],self.after)
            self.assertFalse(r["physical_recovery_verified"])
            self.assertEqual([x[0] for x in self.calls],["GET","POST","GET","GET"])
            with self.assertRaises(ValueError):self.execute()
            effect.assert_called_once()
    def test_foreign_plan(self):
        def foreign(*a):
            r=self.request(*a);r["record"]["binding"]["target"]["service_id"]="c"*25;return r
        with patch("novashop_s3_effect.update_once") as effect:
            with self.assertRaises(ValueError):self.execute(foreign)
            effect.assert_not_called()
    def test_uncertain_transport(self):
        with patch("novashop_s3_effect.update_once",side_effect=TimeoutError) as effect:
            with self.assertRaises(TimeoutError):self.execute()
            self.assertEqual([x[0] for x in self.calls],["GET","POST"])
            with self.assertRaises(ValueError):self.execute()
            effect.assert_called_once()
if __name__=="__main__":unittest.main()
