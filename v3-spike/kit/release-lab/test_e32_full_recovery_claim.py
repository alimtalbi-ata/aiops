"""One-shot claim tests, without Docker or Policy writes."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from e32_full_launch_context import claim_lab_recovery, _EXERCISE_MARKERS
from e32_full_reconcile_context import CLAIM
from oci_transport import digest


class RecoveryClaimTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.private = self.root / "e32-action-private.unit"
        self.private.mkdir(mode=0o700)
        self.pins = self.root / "pins.json"
        self.pins.write_bytes(b"fixture")
        self.marker = self.root / _EXERCISE_MARKERS["RECOVERED"]
        self.marker.write_bytes(self.pins.read_bytes())
        self.cold = SimpleNamespace(ROOT=self.root, SOURCE="a"*40, PRODUCER_RUN=123,
                                    docker=lambda *args: "receiver")
        self.plan = {"cold_preflight":{"receiver_daemon":"receiver"},
                     "compose_overlay":{"services":{}}, "signed_support_sha256":"support", "bom_sha256":"bom", "archive_sha256":"tar"}

    def claim(self, verdict="RECOVERED"):
        return claim_lab_recovery(self.cold,self.pins,self.marker,self.private,source=self.cold.SOURCE,
                                  producer=123,expected=verdict)

    def test_exact_plan_claimed_only_once_and_has_no_authority(self):
        with patch("e32_full_launch_context._pinned_plan", return_value=self.plan) as admitted, \
             patch("e32_full_launch_context.prepare_signed_sql_binds") as sql:
            self.assertEqual(self.claim(),"receiver")
            with self.assertRaisesRegex(ValueError,"already claimed"):
                self.claim()
            admitted.assert_called_once()
            sql.assert_called_once_with(self.root/"receiver-inbox"/"bundle","support")
        raw = (self.private/"plan.json").read_bytes()
        j = json.loads((self.root/"e32-action-claimed/tuple.json").read_bytes())
        self.assertEqual(j["classification"],CLAIM)
        self.assertEqual(j["plan_sha256"],digest(raw))
        self.assertIs(j["action_execution_attested"],False)
        self.assertIs(j["production_authorized"],False)

    def test_foreign_marker_and_verdict_rejected_before_probe(self):
        self.marker.write_bytes(b"different")
        with patch("e32_full_launch_context._pinned_plan") as probe:
            with self.assertRaisesRegex(ValueError,"activation marker"):
                self.claim()
            with self.assertRaisesRegex(ValueError,"foreign marker"):
                self.claim("NOT_RECOVERED")
            probe.assert_not_called()
        self.assertFalse((self.root/"e32-action-claimed").exists())

    def test_nonrecovery_has_its_own_marker_and_claim(self):
        self.marker = self.root / _EXERCISE_MARKERS["NOT_RECOVERED"]
        self.marker.write_bytes(self.pins.read_bytes())
        with patch("e32_full_launch_context._pinned_plan", return_value=self.plan), \
             patch("e32_full_launch_context.prepare_signed_sql_binds"):
            self.assertEqual(self.claim("NOT_RECOVERED"), "receiver")
        j = json.loads((self.root/"e32-action-claimed/tuple.json").read_bytes())
        self.assertEqual(j["expected_verdict"], "NOT_RECOVERED")

    def test_live_daemon_switch_refuses_reservation(self):
        self.cold.docker = lambda *args: "foreign"
        with patch("e32_full_launch_context._pinned_plan", return_value=self.plan):
            with self.assertRaisesRegex(ValueError,"changed before reservation"):
                self.claim()
        self.assertFalse((self.root/"e32-action-claimed").exists())
