"""Exercise the deploy command sequence without starting Docker or a relay."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from enterprise_config import deploy

PROJECT = "v3-lab-readiness"
STATUS = ["mattermost", "status"]


class DeployMattermostReadiness(unittest.TestCase):
    def recipe(self, root, *, enabled=True, verify=False, outcome="ok"):
        receiver = root / "receiver"
        config = {"environment":"lab", "project":PROJECT,
                  "modules":{"core":True,"observability":False,"n8n":False,
                             "glpi":False,"mattermost":enabled},
                  "ports":{"glpi":18081,"mattermost":18082},
                  "mattermost_binding_dir":str(root/"binding") if enabled else None}
        calls = []
        def child(args, **kw):
            calls.append(args[2:])
            self.assertTrue(kw["check"])
            self.assertEqual(args[-1], "--authorized-lab")
            if args[2] == "install":
                receiver.mkdir()
            if args[2:4] != STATUS:
                return subprocess.CompletedProcess(args, 0)
            self.assertEqual(args[4:8], [str(receiver), PROJECT, "--verify-http", "--authorized-lab"])
            self.assertTrue(receiver.is_dir())
            if outcome == "failed":
                raise subprocess.CalledProcessError(1,args)
            receipt = {"classification":"V3_MATTERMOST_LAB_LIFECYCLE", "operation":"status",
                       "project":PROJECT+"-mattermost", "url":"http://127.0.0.1:18082",
                       "http_status":200,"http_verified":True,
                       "relay_authenticated":False, "production_authorized":False}
            if outcome == "foreign":
                receipt["project"] = "v3-lab-other-mattermost"
            return subprocess.CompletedProcess(args,0,stdout=json.dumps(receipt).encode())
        log = io.StringIO()
        with patch("mattermost_binding_preflight.inspect") as binding, \
             patch("enterprise_config.subprocess.run", side_effect=child), \
             contextlib.redirect_stdout(log):
            if verify and not enabled:
                with self.assertRaises(ValueError):
                    deploy(config,root,receiver,verify_mattermost_http=True)
                binding.assert_not_called()
            elif outcome == "ok":
                result = deploy(config,root,receiver,verify_mattermost_http=verify)
                self.assertEqual("mattermost_http_verified" in result, verify)
                self.assertFalse(result["functional_qualification"])
            else:
                with self.assertRaises((ValueError,subprocess.CalledProcessError)):
                    deploy(config,root,receiver,verify_mattermost_http=verify)
                self.assertTrue(receiver.is_dir())
        return calls, [json.loads(line) for line in log.getvalue().splitlines()]

    def test_existing_default_does_not_probe(self):
        with tempfile.TemporaryDirectory() as d:
            calls,_ = self.recipe(Path(d))
            self.assertEqual([x[:2] for x in calls],
                             [["install",d],["enable","mattermost"]])

    def test_opt_in_after_existing_steps(self):
        with tempfile.TemporaryDirectory() as d:
            calls,log = self.recipe(Path(d),verify=True)
            self.assertEqual([x[:2] for x in calls],
                             [["install",d],["enable","mattermost"],STATUS])
            self.assertEqual(log[-1],{"phase":"mattermost_http","state":"VERIFIED","http_status":200})

    def test_disabled_module_refused_before_any_command(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.recipe(Path(d),enabled=False,verify=True),([],[]))

    def test_probe_failure_retains_receiver_and_never_retries(self):
        for outcome in ("failed","foreign"):
            with self.subTest(outcome=outcome), tempfile.TemporaryDirectory() as d:
                calls,log = self.recipe(Path(d),verify=True,outcome=outcome)
                self.assertEqual([x[:2] for x in calls].count(STATUS),1)
                self.assertEqual(log[-1]["state"],"FAILED")
                self.assertTrue(log[-1]["receiver_retained"])

if __name__ == "__main__":
    unittest.main()
