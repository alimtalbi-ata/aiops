"""Mutate detached copies only. Never invoke models, Worker, Policy or Docker."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

from verify_845_learn_scope import assess, inputs


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.data = deepcopy(self.original)

    def test_scopes(self):
        result = assess(*self.data)
        self.assertEqual(result["source_only"]["persisted"], 3)
        self.assertEqual(result["source_only"]["escalated"], 3)
        self.assertEqual(result["source_only"]["advisory_only"], 3)
        self.assertEqual(result["vcenter"]["escalation"], "NOT_PROVEN")
        self.assertEqual(result["installed_learn"], "NOT_PROVEN")
        self.assertEqual(result["l4"], "HOLD")
        self.assertIs(result["production_authorized"], False)

    def test_oci_cannot_claim_learn(self):
        self.data[2]["learn_qualified"] = True
        with self.assertRaisesRegex(ValueError, "installed scope"):
            assess(*self.data)

    def test_spliced_temporal(self):
        self.data[3]["temporal_run_id"] = self.data[0]["temporal_run_id"]
        with self.assertRaisesRegex(ValueError, "crossed episode"):
            assess(*self.data)

    def test_unsupported_cause(self):
        self.data[0]["offline_without_evidence"]["hypothesis"] = "INCIDENT_OBSERVED"
        with self.assertRaisesRegex(ValueError, "missing abstention"):
            assess(*self.data)

    def test_vcenter_changed_vote(self):
        vc, = [c for c in self.data[1]["cases"] if c["incident_type"] == "VCENTER_API_DOWN"]
        vc["admission_diagnostics"]["critic_verdict"] = "AGREE_CANDIDATE"
        with self.assertRaisesRegex(ValueError, "dispute changed"):
            assess(*self.data)

    def test_source_on_wrong_sha(self):
        self.data[5]["source_sha"] = self.data[0]["source_sha"]
        with self.assertRaisesRegex(ValueError, "source scope"):
            assess(*self.data)

    def test_learn_hash_after_restart(self):
        next(r for r in self.data[5]["cases"] if r["learned"])["case_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "learn binding"):
            assess(*self.data)

    def test_case_substitution(self):
        c = self.data[4]["negative_cases"][0]
        foreign = next(x for x in self.data[4]["negative_cases"] if x["incident_type"] != c["incident_type"])
        decision = c["review"]["handoff"]["decision"]
        decision["learned_references"] = foreign["review"]["handoff"]["decision"]["learned_references"]
        with self.assertRaises(ValueError):
            assess(*self.data)

    def test_worker_on_dispute(self):
        self.data[4]["negative_cases"][0]["worker_submissions"] = 1
        with self.assertRaisesRegex(ValueError, "reference reuse"):
            assess(*self.data)

    def test_recurrence_cannot_authorize(self):
        self.data[4]["recurrences"][0]["review"]["handoff"]["decision"]["action_authorized"] = True
        with self.assertRaisesRegex(ValueError, "review binding"):
            assess(*self.data)

    def test_reference_not_applicable_rewritten(self):
        ref = self.data[4]["negative_cases"][0]["review"]["learned_context"]["model_reviews"]["CRITIC"]
        ref[next(iter(ref))] = "APPLICABLE_CHECK"
        with self.assertRaisesRegex(ValueError, "context mismatch"):
            assess(*self.data)

    def test_missing_restart_record(self):
        self.data[5]["cases"].pop()
        with self.assertRaisesRegex(ValueError, "episode overlap"):
            assess(*self.data)


if __name__ == "__main__":
    ScopeTests.original = inputs(Path(sys.argv.pop(1)))
    unittest.main()
