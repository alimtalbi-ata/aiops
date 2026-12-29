import unittest
from unittest.mock import patch
import e36_isolated_models as lab


class PairGuard(unittest.TestCase):
    def test_incomplete_or_extra_roles_never_invoke(self):
        pair = lab.lab_pair("qwen35-9b-shared")
        with patch.object(lab, "invoke") as invoke:
            for bad in ((), pair[:1], pair + pair[:1]):
                self.assertIs(lab.check(bad), False)
            invoke.assert_not_called()

    def test_shared_model_requires_critic(self):
        pair = lab.lab_pair("qwen35-9b-shared")
        self.assertEqual([p["model"] for p in pair], ["qwen3.5:9b"]*2)
        def reply(provider, role, body, candidates, *args, **kwargs):
            selection = dict(candidate_id="C001", evidence_ids=["E001", "E002"],
                             reference_ids=[], verdict="SELECT_CANDIDATE" if role=="ANALYST" else "ABSTAIN")
            return [selection], dict(status="VALIDATED", latency_ms=1)
        with patch.object(lab, "invoke", side_effect=reply) as invoke:
            self.assertIs(lab.check(pair), False)
            self.assertEqual([call.args[1] for call in invoke.call_args_list], ["ANALYST", "CRITIC"])
