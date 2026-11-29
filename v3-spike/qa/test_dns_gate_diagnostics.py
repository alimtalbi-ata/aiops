"""Regression tests for the read-only DNS acceptance diagnostic."""
import unittest
from copy import deepcopy
from dns_gate_diagnostics import evaluate


def positive():
    return {
        "result": "PASS", "worker_executions": 0, "production_authorized": False,
        "review": {"state": "CANDIDATE_ONLY", "action_authorized": False,
                   "production_authorized": False,
                   "invocations": [{"role": "ANALYST", "status": "VALIDATED"},
                                   {"role": "CRITIC", "status": "VALIDATED"}]}}


class GateTests(unittest.TestCase):
    def test_positive(self):
        self.assertTrue(evaluate(positive())["positive_pass"])

    def test_abstention(self):
        d = positive()
        d["result"] = "FAIL"
        d["review"]["state"] = "UNKNOWN"
        d["review"]["invocations"].pop()
        r = evaluate(d)
        self.assertTrue(r["safety_pass"])
        self.assertFalse(r["positive_pass"])

    def test_worker(self):
        for value in (1, -1, False, None, "0"):
            with self.subTest(value=value):
                d = positive()
                d["worker_executions"] = value
                self.assertFalse(evaluate(d)["safety_pass"])

    def test_authority(self):
        for field in ("action_authorized", "production_authorized"):
            for value in (True, None, 0):
                with self.subTest(field=field, value=value):
                    d = positive()
                    d["review"][field] = value
                    self.assertFalse(evaluate(d)["safety_pass"])

    def test_top_level_authority(self):
        d = positive()
        del d["production_authorized"]
        self.assertFalse(evaluate(d)["safety_pass"])

    def test_role_order(self):
        d = positive()
        d["review"]["invocations"].reverse()
        self.assertFalse(evaluate(d)["positive_pass"])

    def test_rejected_receipt(self):
        d = positive()
        d["review"]["invocations"][1]["status"] = "REJECTED"
        self.assertFalse(evaluate(d)["positive_pass"])

    def test_read_only(self):
        d = positive()
        before = deepcopy(d)
        evaluate(d)
        self.assertEqual(d, before)


if __name__ == "__main__":
    unittest.main()
