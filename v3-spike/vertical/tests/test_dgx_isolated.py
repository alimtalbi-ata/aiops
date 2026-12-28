import unittest
from unittest.mock import patch
import e36_isolated_models as probe


class Isolated(unittest.TestCase):
    @patch.object(probe, "invoke")
    def test_abstention_stops(self, call):
        call.return_value = (({"verdict": "ABSTAIN"}, {}), dict(status="VALIDATED", latency_ms=1))
        self.assertFalse(probe.check(probe.lab_pair()))
        self.assertEqual(call.call_count, 1)

    @patch.object(probe, "check", return_value=True)
    @patch.object(probe, "read", return_value={"models": []})
    def test_inventory_and_missing_models(self, read, check):
        self.assertEqual(probe.main(False), 0)
        check.assert_not_called()
        self.assertEqual(probe.main(True), 1)
        check.assert_called_once()

    @patch.object(probe, "invoke")
    def test_critic_receives_selection(self, call):
        receipt = dict(status="VALIDATED", latency_ms=2)
        selection = dict(candidate_id="C001", evidence_ids=["E002","E001"], reference_ids=[])
        call.side_effect = [((dict(selection, verdict="SELECT_CANDIDATE"), {}), receipt),
                            ((dict(selection, verdict="CHALLENGE_CANDIDATE"), {}), receipt)]
        self.assertTrue(probe.check(probe.lab_pair()))
        self.assertEqual(call.call_args.args[2]["analyst_selection"], selection)
