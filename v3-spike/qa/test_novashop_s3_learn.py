"""Targeted model provenance and no-fixture Learn gate tests."""
import copy
import unittest
from unittest.mock import Mock
from model_attestation import SPECS
from novashop_s3_learn import validate_model_gate,validate_candidate
class LearnGateTests(unittest.TestCase):
    def fixture(self):
        models=[{"model":name,"manifest_sha256":sha,"expected_digest":sha,"full_digest_preconfigured":True,
                 "engine_version":"0.11.4"} for name,sha in SPECS]
        report={"classification":"NOVASHOP_E34_PHYSICAL_WORKER_LAB","model_mode":"PINNED_REAL_MODELS",
                "result":"PASS","real_model_invocations":2,"fixture_model_invocations":0,
                "model_digests_unchanged":True,"models":models}
        calls=[{"role":role,"model":name,"prompt_version":"E34_V2","request_bytes":100,"request_count":1,
                "retry_count":0,"cost":None,"ttft_ms":None,"provider_identity_attested":False,
                "usage_source":"provider_reported","prompt_tokens":50,"completion_tokens":10,"total_tokens":60,
                "latency_ms":10,"status":"VALIDATED"} for role,(name,_) in zip(("ANALYST","CRITIC"),SPECS)]
        return report,{"invocations":calls,"state":"OBSERVATION_SUPPORTED","receipt_persisted":True},copy.deepcopy(models)
    def test_pinned_model_gate(self):
        self.assertTrue(validate_model_gate(*self.fixture()))
    def test_fixture_and_bad_model_refused(self):
        for key,val in (("classification","NOVASHOP_E34_PHYSICAL_WORKER_COMPONENT_FIXTURE"),("result","PASS_COMPONENT_ONLY"),
                        ("model_mode","DETERMINISTIC_COMPONENT_FIXTURE"),("fixture_model_invocations",2),
                        ("real_model_invocations",0),("model_digests_unchanged",False)):
            r,v,m=self.fixture();r[key]=val
            with self.subTest(key=key),self.assertRaises(ValueError):validate_model_gate(r,v,m)
        r,v,m=self.fixture();m[1]["manifest_sha256"]="0"*64
        with self.assertRaises(ValueError):validate_model_gate(r,v,m)
        r,v,m=self.fixture();v["invocations"][1]["model"]="novashop-fixture-critic"
        with self.assertRaises(ValueError):validate_model_gate(r,v,m)
    def test_fail_closed_before_readers(self):
        reader=Mock(side_effect=RuntimeError("must not read"))
        for r in ({"classification":"NOVASHOP_E34_PHYSICAL_WORKER_COMPONENT_FIXTURE","result":"PASS_COMPONENT_ONLY"},
                  {"classification":"NOVASHOP_E34_PHYSICAL_WORKER_LAB","model_mode":"PINNED_REAL_MODELS","result":"FAIL"}):
            with self.assertRaises(ValueError):
                validate_candidate(r,connect=reader,journal=reader,verify=reader,comparison=reader,
                                   read_original=reader,read_history=reader,read_models=reader)
        reader.assert_not_called()
if __name__=="__main__":unittest.main()
