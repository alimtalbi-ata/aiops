"""Transport contract tests, not actual Temporal/target execution."""
import os,unittest
from unittest.mock import patch
from worker import v3_capacity_activity as a
from worker.test_v3_autonomous_contract import A,R,CapacityContractTest

ENV={"AIOPS_LAB_AUTONOMY_PROFILE":"CAPACITY_DISPOSABLE_LAB_V1","AIOPS_V3_BOUNDARY":"1",
     "CORE_URL":"http://core:810","TEMPORAL_ADDRESS":"temporal:7233","AIOPS_V3_CAPACITY_TARGET":"http://capacity-target:817",
     "AIOPS_INTERNAL_TOKEN":"i"*32,"V3_CAPACITY_ACTIVITY_TOKEN":"a"*64,"V3_CAPACITY_READBACK_TOKEN":"b"*64}

class CapacityTransportTest(unittest.TestCase):
    def test_explicit_opt_in(self):
        with patch.dict(os.environ,{},clear=True):self.assertFalse(a.capacity_enabled())
        with patch.dict(os.environ,ENV,clear=True):self.assertTrue(a.capacity_enabled())
        for changes in ({"AIOPS_LAB_AUTONOMY_PROFILE":"E17_DISPOSABLE_LAB_V1"},
                        {"AIOPS_V3_CAPACITY_TARGET":"http://other:817"},
                        {"V3_CAPACITY_READBACK_TOKEN":"a"*64}):
            with patch.dict(os.environ,{**ENV,**changes},clear=True):self.assertFalse(a.capacity_enabled())

    def test_exact_transports_all_families(self):
        from worker.v3_autonomous_contract import CAPACITY_SCOPES
        for kind in CAPACITY_SCOPES:
            receipt,proof=CapacityContractTest().pair(kind)
            with patch.dict(os.environ,ENV,clear=True),patch.object(a,"read_json",side_effect=[{"run":R},receipt,proof,{"run":R}]) as call:
                self.assertEqual(a.restore_capacity(R["run_id"],A),receipt)
                self.assertEqual(call.call_count,4)
                self.assertEqual(call.call_args_list[1].args,
                    ("capacity-target",817,"POST","/internal/capacity/restore","a"*64,{"workflow_id":R["run_id"],**A}))
                self.assertEqual(call.call_args_list[2].args,("policy",813,"GET","/internal/capacity/admissions/"+A["admission_id"],"b"*64))

    def test_ambiguous_action_never_retried(self):
        with patch.dict(os.environ,ENV,clear=True),patch.object(a,"read_json",side_effect=[{"run":R},TimeoutError()]) as call:
            with self.assertRaises(TimeoutError):a.restore_capacity(R["run_id"],A)
            self.assertEqual(call.call_count,2)

    def test_no_receipt_without_policy_readback(self):
        receipt,proof=CapacityContractTest().pair("CPU_SATURATION")
        proof["execution_status"]="EXECUTED"
        with patch.dict(os.environ,ENV,clear=True),patch.object(a,"read_json",side_effect=[{"run":R},receipt,proof]) as call:
            with self.assertRaises(ValueError):a.restore_capacity(R["run_id"],A)
            self.assertEqual(call.call_count,3)

class LabHTTPResponseTest(unittest.TestCase):
    def test_refusals_expose_status_only_and_never_retry(self):
        from worker.v3_e17_activity import read_json,LabHTTPResponseError
        for status in (401,404,409,422,503,500):
            with self.subTest(status=status),patch("worker.v3_e17_activity.http.client.HTTPConnection") as factory:
                conn=factory.return_value
                response=conn.getresponse.return_value
                response.status=status
                response.read.return_value=b'{"detail":"PRIVATE_RESPONSE"}'
                with self.assertRaises(LabHTTPResponseError) as error:
                    read_json("worker",815,"POST","/PRIVATE_PATH","PRIVATE_TOKEN",{"private":"PRIVATE_BODY"})
                self.assertEqual(error.exception.status,status)
                self.assertEqual(str(error.exception),"LAB HTTP response rejected: status=%d"%status)
                conn.request.assert_called_once()
                response.read.assert_called_once_with(65537)
                conn.close.assert_called_once()

    def test_success_and_oversize_still_fail_closed(self):
        from worker.v3_e17_activity import read_json
        with patch("worker.v3_e17_activity.http.client.HTTPConnection") as factory:
            conn=factory.return_value
            response=conn.getresponse.return_value
            response.status=200
            response.read.return_value=b'{"ok":true}'
            self.assertEqual(read_json("worker",815,"GET","/health","private"),{"ok":True})
            response.read.return_value=b"x"*65537
            with self.assertRaises(ValueError):read_json("worker",815,"GET","/health","private")
            self.assertEqual(conn.request.call_count,2)
            self.assertEqual(conn.close.call_count,2)

if __name__=="__main__":unittest.main()
