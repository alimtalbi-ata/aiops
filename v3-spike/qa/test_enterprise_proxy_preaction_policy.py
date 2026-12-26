"""Regression for the shared live Policy agreement guard."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"app"))
from enterprise_proxy_policy_preflight import _require_current_agreement

class PolicyAgreementTests(unittest.TestCase):
    def fixture(self):
        aliases=["O001","O002","O003"]
        return {"invocations":[{"role":role,"model":model,"status":"VALIDATED",
            "prompt_version":"E33_V4","request_count":1,"retry_count":0}
            for role,model in (("ANALYST","a"),("CRITIC","c"))],
            "analyst":{"candidate_id":"C001","observation_aliases":aliases,"verdict":"SELECT_CANDIDATE"},
            "critic":{"candidate_id":"C001","observation_aliases":aliases,"verdict":"AGREE_CANDIDATE"}}

    def test_current_agreement(self):
        _require_current_agreement(self.fixture())

    def test_bounded_retry_agreement(self):
        for analyst_retry, critic_retry in (
            (0,0), (1,0), (0,1), (1,1)
        ):
            with self.subTest(
                analyst=analyst_retry, critic=critic_retry
            ):
                a=self.fixture()
                for call,retry in zip(
                    a["invocations"], (analyst_retry,critic_retry)
                ):
                    call["request_count"]=1+retry
                    call["retry_count"]=retry
                _require_current_agreement(a)

    def test_invalid_retry_counters(self):
        for requests,retries in (
            (0,0), (1,1), (2,0), (3,2),
            (2,-1), (True,0), (1,False),
            (1.0,0), (2,1.0), ("2",1), (2,"1")
        ):
            for index in (0,1):
                with self.subTest(
                    requests=requests,retries=retries,role=index
                ):
                    a=self.fixture()
                    a["invocations"][index].update(
                        request_count=requests,retry_count=retries
                    )
                    with self.assertRaisesRegex(
                        ValueError,"two validated agreeing models required"
                    ):
                        _require_current_agreement(a)

    def test_retry_does_not_override_policy_guards(self):
        for field,value in (
            ("prompt_version","E33_V2"),
            ("status","REJECTED"),
            ("status","UNAVAILABLE_OR_INVALID"),
            ("model","a"),
            ("role","ANALYST")
        ):
            with self.subTest(field=field,value=value):
                a=self.fixture()
                a["invocations"][1].update(
                    request_count=2,retry_count=1
                )
                a["invocations"][1][field]=value
                with self.assertRaises(ValueError):
                    _require_current_agreement(a)
        a=self.fixture()
        a["invocations"][1].update(
            request_count=2,retry_count=1
        )
        a["critic"]["verdict"]="CHALLENGE_CANDIDATE"
        with self.assertRaises(ValueError):
            _require_current_agreement(a)

    def test_stale_and_mixed_versions(self):
        for versions in (("E33_V2","E33_V2"),("E33_V2","E33_V4"),("E33_V4","E33_V2")):
            with self.subTest(versions=versions):
                a=self.fixture()
                for call,version in zip(a["invocations"],versions):
                    call["prompt_version"]=version
                with self.assertRaisesRegex(ValueError,"two validated agreeing models required"):
                    _require_current_agreement(a)

    def test_invalid_agreement(self):
        for field,value in (("model","a"),("status","INVALID"),("retry_count",1),("request_count",2),("role","ANALYST")):
            with self.subTest(field=field):
                a=self.fixture()
                a["invocations"][1][field]=value
                with self.assertRaises(ValueError):
                    _require_current_agreement(a)
        a=self.fixture()
        a["critic"]["verdict"]="CHALLENGE_CANDIDATE"
        with self.assertRaises(ValueError):
            _require_current_agreement(a)

if __name__=="__main__":
    unittest.main()
