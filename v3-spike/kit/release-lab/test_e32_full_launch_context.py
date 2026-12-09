"""Launcher provenance rejects a substituted daemon without a state change."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from e32_full_launch_context import prepare_launch_context

BASE = {"source_sha": "pinned", "producer_run": 123, "action_authorized": False,
        "runtime_qualified": False}
PLAN = BASE | {"classification": "E32_FULL_SIGNED_RECEIVER_LOCAL_OVERLAY_ONLY",
               "archive_sha256": "archive", "bom_sha256": "bom",
               "production_authorized": False,
               "cold_preflight": BASE | {"receiver_daemon": "receiver", "images": 24,
                                         "application_containers_started": 0},
               "owner_import_only": BASE | {"classification": "V3_E32_FULL_OWNER_IMPORT_ONLY",
                                            "receiver_daemon": "receiver", "service_started": False}}


class TestLaunchContext(unittest.TestCase):
    def call(self, plan, daemon=("receiver", "receiver"), *, source="pinned"):
        sequence = iter(daemon)
        def docker(*args):
            self.assertEqual(args, ("info", "--format", "{{.ID}}"))
            return next(sequence)
        cold = SimpleNamespace(SOURCE="pinned", PRODUCER_RUN=123, docker=docker)
        args = SimpleNamespace(producer_daemon="producer", bom_sha="bom", archive_sha="archive")
        def full_overlay(a, c, *, probe_owner):
            self.assertIs(a, args)
            self.assertIs(c, cold)
            self.assertIs(probe_owner, True)
            self.called += 1
            return plan
        self.called = 0
        with patch("e32_full_launch_context.import_module", return_value=SimpleNamespace(full_overlay=full_overlay)):
            return prepare_launch_context(args, cold, source=source, producer_run=123,
                                          receiver_daemon="receiver")

    def test_matched_local_plan(self):
        self.assertIs(self.call(PLAN), PLAN)
        self.assertEqual(self.called, 1)

    def test_refuses_foreign_tuple_or_daemon_before_reader(self):
        for kwargs in ({"source":"foreign"}, {"daemon":("foreign",)}):
            with self.assertRaises(ValueError):
                self.call(PLAN, **kwargs)
            self.assertEqual(self.called, 0)

    def test_refuses_substituted_receipt_even_with_same_bom(self):
        for key in ("cold_preflight", "owner_import_only"):
            plan = deepcopy(PLAN)
            plan[key]["receiver_daemon"] = "foreign"
            with self.assertRaisesRegex(ValueError, "foreign E32 launcher handoff"):
                self.call(plan)

    def test_refuses_daemon_switch_after_reader(self):
        with self.assertRaisesRegex(ValueError, "daemon changed after admission"):
            self.call(PLAN, daemon=("receiver", "foreign"))
