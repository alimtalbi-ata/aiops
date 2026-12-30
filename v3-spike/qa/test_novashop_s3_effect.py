"""Fixture-only effect fence; no Docker or real mutation."""
import unittest
from unittest.mock import patch
from test_novashop_s3_admission import AdmissionTests
from novashop_s3_effect import execute_once,read_effect

class EffectTests(unittest.TestCase):
    def setUp(self):
        self.fixture=AdmissionTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.j=self.fixture.journal
        a=self.fixture.issue()
        b=self.j.read(a["admission_id"])["record"]["binding"]
        self.args={**a,"review_id":b["review_id"],"plan_sha256":b["plan_sha256"]}
        self.after=dict(b["target"],replicas=1,service_version=b["target"]["service_version"]+1)
    def test_consumed_once(self):
        with patch("novashop_s3_effect.update_once",return_value=self.after) as effect:
            r=execute_once(self.j,self.args,execution_enabled=lambda:True)
            self.assertEqual(r,read_effect(self.j,self.args["admission_id"]))
            self.assertFalse(r["worker_action_verified"])
            self.assertFalse(r["physical_recovery_verified"])
            with self.assertRaises(ValueError):execute_once(self.j,self.args,execution_enabled=lambda:True)
            effect.assert_called_once()
    def test_uncertain_effect_no_retry(self):
        with patch("novashop_s3_effect.update_once",side_effect=TimeoutError) as effect:
            with self.assertRaises(TimeoutError):execute_once(self.j,self.args,execution_enabled=lambda:True)
            self.assertIsNotNone(self.j.read(self.args["admission_id"])["consumed_at"])
            with self.assertRaises(ValueError):execute_once(self.j,self.args,execution_enabled=lambda:True)
            effect.assert_called_once()
    def test_oci_capability_required_before_consumption(self):
        # A digest alone, without the signed-install capability, never executes.
        self.j._owner._expected_oci_image="127.0.0.1:15080/aiops-v3/nova-s3@sha256:"+"a"*64
        with patch("novashop_s3_effect.update_once") as effect:
            for owner in (None,object()):
                with self.assertRaises(ValueError):
                    execute_once(self.j,self.args,execution_enabled=lambda:True,oci_install=owner)
                self.assertIsNone(self.j.read(self.args["admission_id"])["consumed_at"])
            effect.assert_not_called()
    def test_disabled_no_consumption(self):
        with patch("novashop_s3_effect.update_once") as effect:
            with self.assertRaises(ValueError):execute_once(self.j,self.args,execution_enabled=lambda:False)
            self.assertIsNone(self.j.read(self.args["admission_id"])["consumed_at"])
            effect.assert_not_called()
if __name__=="__main__":unittest.main()
