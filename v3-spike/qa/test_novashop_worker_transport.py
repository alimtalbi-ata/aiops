"""Use existing admission/effect fixtures to verify the Worker transport."""
import copy
import unittest
from unittest.mock import patch
from test_novashop_s3_admission import AdmissionTests
from novashop_s3_effect import execute_once,read_effect
from worker.v3_novashop_transport import execute_transport,validate_target,validate_state,digest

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
    def test_explicit_oci_pin_only(self):
        pin="127.0.0.1:15080/aiops-v3/nova-s3@sha256:"+"a"*64
        target=copy.deepcopy(self.j.read(self.args["admission_id"])["record"]["binding"]["target"])
        source=target["image"]
        target["image"]=pin
        validate_target(target,0,expected_oci_image=pin)
        with self.assertRaises(ValueError):validate_target(target,0)
        for bad in (pin[:-1]+"b",pin.replace("nova-s3","nova-redis"),
                    pin.replace("127.0.0.1","example.invalid"),source,pin.split("@")[0]+":ci"):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                validate_target(dict(target,image=bad),0,expected_oci_image=pin)
        with self.assertRaises(ValueError):validate_target(target,0,expected_oci_image=pin.replace("nova-s3","nova-api"))
    def test_oci_plan_binding_and_no_effect_without_exact_pin(self):
        pin="127.0.0.1:15080/aiops-v3/nova-s3@sha256:"+"a"*64
        state=copy.deepcopy(self.j.read(self.args["admission_id"]))
        b=state["record"]["binding"]
        b["target"]["image"]=pin
        b["plan_sha256"]=digest([b["profile"],b["lab_action"]["action"],b["target"],b["review_receipt_sha256"]])
        state["admission_sha256"]=digest(state["record"])
        args=dict(self.args,admission_sha256=state["admission_sha256"],plan_sha256=b["plan_sha256"])
        self.assertEqual(validate_state(state,self.run,args,consumed=False,expected_oci_image=pin),b)
        for expected in (None,pin[:-1]+"b"):
            calls=[]
            def transport(method,path,body):
                calls.append(method)
                if method!="GET":self.fail("unexpected effect")
                return copy.deepcopy(state)
            with self.assertRaises(ValueError):
                execute_transport(self.run["run_id"],args,lambda _:copy.deepcopy(self.run),transport,expected_oci_image=expected)
            self.assertEqual(calls,["GET"])
    def test_uncertain_transport(self):
        with patch("novashop_s3_effect.update_once",side_effect=TimeoutError) as effect:
            with self.assertRaises(TimeoutError):self.execute()
            self.assertEqual([x[0] for x in self.calls],["GET","POST"])
            with self.assertRaises(ValueError):self.execute()
            effect.assert_called_once()
if __name__=="__main__":unittest.main()
