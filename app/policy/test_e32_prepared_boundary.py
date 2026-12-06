"""Offline regression for the E32 owner-to-Policy plan boundary."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from . import lab_autonomy, lab_authority


def fixture():
    keys = dict(review_id="PAI-" + "1" * 32, run_id="RUN-" + "A" * 16,
                incident_id="INC-CI-INGEST-" + "2" * 32, target_id="3" * 32,
                binding_sha256="4" * 64, receipt_sha256="5" * 64)
    denied = dict(max_attempts=0, action_authorized=False,
                  production_authorized=False, operational_decision="DENY")
    prepared = dict(keys, **denied, classification="E32_PRIVATE_ADMISSION_INPUT_ONLY",
                    observation_sha256="6" * 64, deadline_monotonic_ns=10**14)
    snapshot = dict(record={"review_id": keys["review_id"]},
                    live={"observation_sha256": prepared["observation_sha256"]})
    preflight = dict(keys, **denied, decision="PREFLIGHT_PASSED")
    canonical = dict(denied, run_id=keys["run_id"], evidence_count=3,
                     plan_sha256=lab_autonomy.digest(prepared))
    return dict(prepared=prepared, snapshot=snapshot), preflight, canonical


class E32PreparedBoundaryTest(unittest.TestCase):
    def run_observer(self, packets, expected):
        _, preflight, canonical = fixture()
        with patch.object(lab_autonomy, "evaluate_dependency_preflight", return_value=preflight) as verify, \
             patch.object(lab_authority, "checked_dependency_context", return_value=canonical) as core:
            def owner(_):
                return next(packets)
            if expected == "pass":
                result = lab_authority.observed_dependency_readback(
                    preflight["review_id"], owner, readers=(None, None))
                self.assertEqual(result["plan_sha256"], canonical["plan_sha256"])
                self.assertIs(result["owner_rechecked_after_canonical_read"], True)
                self.assertIs(result["action_authorized"], False)
                self.assertEqual(result["max_attempts"], 0)
                self.assertEqual(verify.call_count, 2)
                self.assertEqual(core.call_count, 1)
            else:
                with self.assertRaisesRegex(ValueError, expected):
                    lab_authority.observed_dependency_readback(
                        preflight["review_id"], owner, readers=(None, None))
                if expected == "unverified E32 prepared plan":
                    verify.assert_not_called()
                    core.assert_not_called()
                else:
                    self.assertEqual(verify.call_count, 2)
                    self.assertEqual(core.call_count, 1)

    def test_exact_canonical_plan_keeps_deny(self):
        pkt, _, _ = fixture()
        self.run_observer(iter((pkt, pkt)), "pass")

    def test_rejects_bad_plan_before_canonical_reads(self):
        mutations = (
            ("deadline_monotonic_ns", True), ("deadline_monotonic_ns", 0),
            ("deadline_monotonic_ns", -1), ("deadline_monotonic_ns", "100"),
            ("deadline_monotonic_ns", 100.0), ("extra", None),
            ("classification", "FOREIGN"), ("max_attempts", False),
            ("max_attempts", 1), ("action_authorized", True),
            ("production_authorized", True), ("operational_decision", "ALLOW"),
        )
        for field, value in mutations:
            with self.subTest(field=field, value=value):
                pkt, _, _ = fixture()
                pkt["prepared"][field] = value
                self.run_observer(iter((pkt,)), "unverified E32 prepared plan")
        pkt, _, _ = fixture()
        del pkt["prepared"]["deadline_monotonic_ns"]
        self.run_observer(iter((pkt,)), "unverified E32 prepared plan")

    def test_deadline_not_renewed_by_second_read(self):
        first, _, _ = fixture()
        second = deepcopy(first)
        second["prepared"]["deadline_monotonic_ns"] += 1
        self.run_observer(iter((first, second)), "owner or reviewed plan changed")


if __name__ == "__main__":
    unittest.main()
