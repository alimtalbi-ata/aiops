"""Real local probes, model transport fixtures, strict live review boundaries."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from enterprise_proxy_preaction import EnterprisePreactionOwner
from enterprise_proxy_preaction_review import review
from lab_enterprise_component_proxies import EnterpriseProxy,KINDS,digest
from test_enterprise_proxy_ai_review import A,C,fake


def answer(role,provider,payload,timeout_seconds,*,domain):
    if domain!="ENTERPRISE_PROXY_PREACTION_V1":
        raise ValueError("wrong domain")
    if not 1<=timeout_seconds<=60:
        raise ValueError("unbounded timeout")
    o,r=fake(role,provider,payload,timeout_seconds,domain="ENTERPRISE_PROXY_ARCHIVE_V1")
    o["evidence_ids"]=["O001","O002","O003"]
    r["prompt_version"]="E33_V4"
    return o,r


class TransportRetryTests(unittest.TestCase):

    def test_critic_recovers_after_first_attempt_timeout(self):
        import json
        from unittest.mock import MagicMock
        from dual_model_advisory import call, _validate
        from ai_invocation_ledger import validate_receipt

        candidate = {
            "candidate_id": "C001",
            "evidence_ids": ["O001", "O002", "O003"]
        }
        context = {
            "candidates": [candidate],
            "analyst_selection": {
                **candidate, "verdict": "SELECT_CANDIDATE"
            }
        }
        decision = {
            **candidate, "verdict": "AGREE_CANDIDATE"
        }
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({
            "model": C["model"],
            "choices": [{
                "finish_reason": "stop",
                "message": {"content": json.dumps(decision)}
            }]
        }).encode()

        with patch("dual_model_advisory.build_opener") as opener:
            opener.return_value.open.side_effect = [
                TimeoutError(), response
            ]
            with patch("dual_model_advisory.time.monotonic",
                       side_effect=[100, 140]):
                result, receipt = call(
                    "CRITIC", C, context, 60,
                    domain="ENTERPRISE_PROXY_PREACTION_V1"
                )

            calls = opener.return_value.open.call_args_list
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0].kwargs["timeout"], 40)
            self.assertEqual(calls[1].kwargs["timeout"], 20)
            self.assertEqual(receipt["request_count"], 2)
            self.assertEqual(receipt["retry_count"], 1)
            self.assertEqual(receipt["prompt_version"], "E33_V4")
            self.assertEqual(receipt["status"], "RECEIVED")
            checked = _validate(
                result, {"C001": candidate}, "CRITIC", "C001"
            )
            self.assertEqual(checked["verdict"], "AGREE_CANDIDATE")
            receipt["status"] = "VALIDATED"
            validate_receipt(receipt)


    def test_enterprise_first_attempt_reserves_retry_budget(self):
        from dual_model_advisory import call
        context={"candidates":[{"candidate_id":"C001","evidence_ids":["O001"]}]}
        for budget,first in ((60,40),(30,20),(10,7),(3,2),(2,2),(1,1)):
            with self.subTest(budget=budget):
                with patch("dual_model_advisory.build_opener") as opener:
                    opener.return_value.open.side_effect=TimeoutError()
                    with patch("dual_model_advisory.time.monotonic",
                               side_effect=[100,100+first]):
                        result,receipt=call(
                            "ANALYST",A,context,budget,
                            domain="ENTERPRISE_PROXY_PREACTION_V1")
                    calls=opener.return_value.open.call_args_list
                    self.assertEqual(calls[0].kwargs["timeout"],first)
                    self.assertEqual(len(calls),2 if budget>first else 1)
                    if budget>first:
                        self.assertEqual(calls[1].kwargs["timeout"],budget-first)
                    self.assertEqual(receipt["request_count"],len(calls))
                    self.assertEqual(receipt["retry_count"],len(calls)-1)
                    self.assertIsNone(result)

    def test_other_domains_keep_original_timeout(self):
        from dual_model_advisory import call
        context={"candidates":[{"candidate_id":"C001","evidence_ids":["O001"]}]}
        with patch("dual_model_advisory.build_opener") as opener:
            opener.return_value.open.side_effect=TimeoutError()
            with patch("dual_model_advisory.time.monotonic",
                       side_effect=[100,101]):
                result,receipt=call(
                    "ANALYST",A,context,60,
                    domain=None)
            self.assertEqual(opener.return_value.open.call_count,1)
            self.assertEqual(opener.return_value.open.call_args.kwargs["timeout"],60)
            self.assertEqual(receipt["retry_count"],0)
            self.assertIsNone(result)

    def test_enterprise_http_retry_and_accounting(self):
        import json
        from urllib.error import HTTPError
        from unittest.mock import MagicMock
        from dual_model_advisory import call
        from ai_invocation_ledger import validate_receipt
        context={"candidates":[{"candidate_id":"C001","evidence_ids":["O001"]}]}
        for status,expected in ((503,2),(429,2),(400,1)):
            response=MagicMock()
            response.__enter__.return_value.read.return_value=json.dumps({
                "model":A["model"],"choices":[{"finish_reason":"stop","message":{
                    "content":json.dumps({"candidate_id":"C001","evidence_ids":["O001"],"verdict":"SELECT_CANDIDATE"})}}]}).encode()
            with patch("dual_model_advisory.build_opener") as opener:
                opener.return_value.open.side_effect=[HTTPError(A["endpoint"],status,"test",{},None),response]
                result,receipt=call("ANALYST",A,context,10,domain="ENTERPRISE_PROXY_PREACTION_V1")
                self.assertEqual(opener.return_value.open.call_count,expected)
                self.assertEqual(receipt["request_count"],expected)
                self.assertEqual(receipt["retry_count"],expected-1)
                if expected==2:
                    self.assertEqual(result["verdict"],"SELECT_CANDIDATE")
                    receipt["status"]="VALIDATED"
                else:
                    self.assertIsNone(result)
                validate_receipt(receipt)


    def test_timeout_retry_respects_budget(self):
        from urllib.error import URLError
        from dual_model_advisory import call
        from ai_invocation_ledger import validate_receipt
        context={"candidates":[{"candidate_id":"C001","evidence_ids":["O001"]}]}
        for error in (TimeoutError(),URLError(TimeoutError())):
            for remaining,expected in ((5,2),(0,1)):
                with patch("dual_model_advisory.build_opener") as opener:
                    opener.return_value.open.side_effect=[error,TimeoutError()]
                    with patch("dual_model_advisory.time.monotonic",side_effect=[100,110-remaining]):
                        result,receipt=call("ANALYST",A,context,10,domain="ENTERPRISE_PROXY_PREACTION_V1")
                    self.assertIsNone(result)
                    self.assertEqual(opener.return_value.open.call_count,expected)
                    self.assertEqual(receipt["request_count"],expected)
                    self.assertEqual(receipt["retry_count"],expected-1)
                    if expected==2:
                        self.assertEqual(opener.return_value.open.call_args.kwargs["timeout"],remaining)
                    validate_receipt(receipt)


class FreshReviewTests(unittest.TestCase):
    def test_three_families_exact_aliases_and_one_attempt(self):
        for kind in KINDS:
            with EnterpriseProxy(kind) as target:
                owner=EnterprisePreactionOwner(target)
                target.inject();receipt=owner.observe()
                with patch("enterprise_proxy_preaction_review.call",side_effect=answer) as calls:
                    result=review(owner,receipt,A,C)
                    self.assertEqual(calls.call_count,2)
                    for invocation in calls.call_args_list:
                        candidate = invocation.args[2]["candidates"][0]
                        self.assertEqual(candidate["successful_probes"], {"baseline": 5, "incident": 0, "fresh": 0}, kind)
                        self.assertEqual(candidate["probes_per_phase"], 5)
                    with self.assertRaises(ValueError):review(owner,receipt,A,C)
                    self.assertEqual(calls.call_count,2)
                out=result["review"]
                self.assertEqual(out["state"],"OBSERVATION_SUPPORTED")
                self.assertEqual(out["observation_aliases"],{
                    "O001":digest(receipt["observation"]["baseline"]),
                    "O002":digest(receipt["observation"]["incident"]),
                    "O003":digest(result["fresh_probe"])})
                self.assertEqual(out["review_sha256"],digest({k:v for k,v in out.items() if k!="review_sha256"}))
                for k in ("action_authorized","production_authorized","persisted_evidence","learn_eligible","worker_action_verified","causality_established"):
                    self.assertIs(out[k],False)

    def test_abstain_reject_and_disagree(self):
        for mode in ("abstain","foreign","duplicate","dispute"):
            with EnterpriseProxy("NAS_PROTOCOL_UNAVAILABLE") as target:
                owner=EnterprisePreactionOwner(target);target.inject();receipt=owner.observe()
                def response(*args,**kwargs):
                    o,r=answer(*args,**kwargs)
                    if mode=="abstain":o={"candidate_id":None,"evidence_ids":[],"verdict":"ABSTAIN"}
                    elif mode=="foreign":o["evidence_ids"][-1]="O999"
                    elif mode=="duplicate":o["evidence_ids"][-1]="O001"
                    elif args[0]=="CRITIC":o["verdict"]="CHALLENGE_CANDIDATE"
                    return o,r
                with patch("enterprise_proxy_preaction_review.call",side_effect=response) as calls:
                    out=review(owner,receipt,A,C)["review"]
                    self.assertEqual(calls.call_count,2 if mode=="dispute" else 1)
                    self.assertEqual(out["state"],"DISPUTED" if mode=="dispute" else "UNKNOWN")
                    self.assertIs(out["action_authorized"],False)

    def test_historical_version_refused_in_fresh_review(self):
        for stale_role in ("ANALYST","CRITIC"):
            with EnterpriseProxy("NAS_PROTOCOL_UNAVAILABLE") as target:
                owner=EnterprisePreactionOwner(target);target.inject();receipt=owner.observe()
                def response(*args,**kwargs):
                    o,r=answer(*args,**kwargs)
                    if args[0]==stale_role:r["prompt_version"]="E33_V2"
                    return o,r
                with patch("enterprise_proxy_preaction_review.call",side_effect=response) as calls:
                    with self.assertRaisesRegex(ValueError,"invocation identity mismatch"):
                        review(owner,receipt,A,C)
                    self.assertEqual(calls.call_count,1 if stale_role=="ANALYST" else 2)

    def test_expiry_during_each_model_and_no_retry(self):
        for expired_role in ("ANALYST","CRITIC"):
            with EnterpriseProxy("NAS_PROTOCOL_UNAVAILABLE") as target:
                owner=EnterprisePreactionOwner(target);target.inject();receipt=owner.observe()
                deadline=owner.admission_deadline(receipt)
                def response(*args,**kwargs):
                    o,r=answer(*args,**kwargs)
                    if args[0]==expired_role:clock.return_value=deadline
                    return o,r
                with patch("enterprise_proxy_preaction.time.monotonic_ns",wraps=__import__("time").monotonic_ns) as clock:
                    with patch("enterprise_proxy_preaction_review.call",side_effect=response) as calls:
                        with self.assertRaises(ValueError):review(owner,receipt,A,C)
                        self.assertEqual(calls.call_count,1 if expired_role=="ANALYST" else 2)
                        with self.assertRaises(ValueError):review(owner,receipt,A,C)

    def test_restoration_during_inference_and_wrong_owner(self):
        with EnterpriseProxy("VCENTER_API_DOWN") as target:
            owner=EnterprisePreactionOwner(target);target.inject();receipt=owner.observe()
            def response(*args,**kwargs):
                target.restore(target_id=target.target_id)
                return answer(*args,**kwargs)
            with patch("enterprise_proxy_preaction_review.call",side_effect=response) as calls:
                with self.assertRaises(ValueError):review(owner,receipt,A,C)
                self.assertEqual(calls.call_count,1)
        with patch("enterprise_proxy_preaction_review.call") as calls:
            with self.assertRaises(ValueError):review(object(),receipt,A,C)
            calls.assert_not_called()


if __name__=="__main__":
    unittest.main()
