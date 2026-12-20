import unittest
from unittest.mock import patch
import vcenter_owner_pair as pair
from test_enterprise_proxy_preaction_review import answer


class OwnerPair(unittest.TestCase):
    def exercise(self, mode):
        with pair.EnterpriseProxy(pair.VC) as target:
            owner = pair.EnterprisePreactionOwner(target)
            target.inject()
            receipt = owner.observe()

            def respond(role, provider, payload, budget, *, domain):
                if role == "ANALYST":
                    return answer(role, provider, payload, budget, domain=domain)
                self.assertEqual(domain, "VCENTER_CRITIC_LAB_V4")
                self.assertEqual(payload["analyst_selection"]["verdict"], "SELECT_CANDIDATE")
                _, inv = answer(role, provider, payload, budget, domain="ENTERPRISE_PROXY_PREACTION_V1")
                inv["prompt_version"] = "E33_V7"
                out = dict(payload["candidates"][0]["observations"], verdict="OUTAGE_PERSISTS")
                if mode == "restore":
                    target.restore(target_id=target.target_id)
                if mode == "foreign":
                    out["O003"] = "HEALTHY"
                if mode == "abstain":
                    out["verdict"] = "ABSTAIN"
                return out, inv

            with patch.object(pair, "call", side_effect=respond) as calls:
                if mode == "restore":
                    with self.assertRaisesRegex(ValueError, "live owned fault"):
                        pair.assess(owner, receipt)
                    return
                result = pair.assess(owner, receipt)
                with self.assertRaisesRegex(ValueError, "already attempted"):
                    pair.assess(owner, receipt)
                self.assertEqual(calls.call_count, 2)
                self.assertEqual([x["binding"] for x in result["invocations"]],
                                 [pair.digest(result["aliases"])] * 2)
                self.assertFalse(result["action_authorized"])
                with self.assertRaisesRegex(ValueError, "unowned review"):
                    owner.begin_publication(receipt, result)
                return result

    def test_owner(self):
        self.assertEqual(self.exercise("ok")["state"], "OBSERVATION_SUPPORTED")
        self.exercise("restore")
        self.assertEqual(self.exercise("foreign")["state"], "UNKNOWN")
        self.assertEqual(self.exercise("abstain")["state"], "UNKNOWN")
