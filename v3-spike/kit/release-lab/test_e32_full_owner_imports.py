"""Contract tests with fake Docker, never a runtime qualification."""
import json
import unittest

from e32_full_owner_imports import check_owner, MODULES

PLAN = {"cold_preflight": {"receiver_daemon": "cold", "source_sha": "a" * 40, "producer_run": 123}}
IMAGE = "lab/enterprise-owner@sha256:" + "f" * 64
BOM = {"images": {"enterprise-owner": {"reference": IMAGE}}}


class TestOwnerImports(unittest.TestCase):
    def docker(self, daemon="cold", result=None, residue=False):
        calls = []
        def run(*args):
            calls.append(args)
            if args[0] == "info":
                return daemon
            if args[0] in ("container", "volume"):
                return "unexpected" if residue and any(c[0] == "run" for c in calls) else ""
            self.assertEqual(args[:15], ("run", "--rm", "--pull", "never", "--network", "none",
                "--read-only", "--user", "1000:1000", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges", "--pids-limit", "64"))
            self.assertEqual(args[15:21], ("--entrypoint", "python", IMAGE, "-B", "-c", args[20]))
            self.assertEqual(args[21:], ("a" * 40, json.dumps(MODULES, sort_keys=True)))
            compile(args[20], "owner probe", "exec")
            return json.dumps(sorted(MODULES) if result is None else result)
        return run, calls

    def test_exact_isolated_image_and_no_authority(self):
        run, calls = self.docker()
        result = check_owner(run, PLAN, BOM)
        self.assertEqual([x[0] for x in calls], ["info","container","volume","run","info","container","volume"])
        self.assertIs(result["action_authorized"], False)
        self.assertIs(result["runtime_qualified"], False)

    def test_foreign_daemon_is_refused_before_probe(self):
        run, calls = self.docker(daemon="wrong")
        with self.assertRaisesRegex(ValueError, "same clean receiver"):
            check_owner(run, PLAN, BOM)
        self.assertEqual(len(calls), 1)

    def test_incomplete_or_residue_is_not_a_pass(self):
        for run, reason in ((self.docker(result=[])[0], "incomplete"),
                            (self.docker(residue=True)[0], "left state")):
            with self.assertRaisesRegex(ValueError, reason):
                check_owner(run, PLAN, BOM)
