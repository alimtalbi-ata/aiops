"""Exercise the actual operator wrapper with inert child commands (no Docker)."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

KIT = Path(__file__).resolve().parent


class DeployFailureReceipt(unittest.TestCase):
    def run_deploy(self, failure, *, authorized=True):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            binpath = root / "bin"
            binpath.mkdir()
            shim = binpath / "bash"
            shim.write_text("""#!/bin/sh
set -eu
test "$#" -ge 5
case "$2" in
    install) step=core ;;
    enable) step="$3" ;;
    *) exit 99 ;;
esac
printf '%s\\n' "$step" >> "$TRACE"
if [ "$step" = "$FAILED_PHASE" ]; then exit 31; fi
""")
            shim.chmod(0o700)
            config = root / "config.json"
            config.write_text(json.dumps({
                "environment": "lab", "project": "v3-lab-config-receipt",
                "modules": {name: name != "mattermost" for name in
                            ("core", "observability", "n8n", "glpi", "mattermost")},
                "ports": {"glpi": 18081, "mattermost": 18082},
                "mattermost_binding_dir": None,
            }))
            trace = root / "trace"
            archives = root / "archives"
            archives.mkdir()
            cmd = ["/bin/bash", str(KIT / "aiops"), "deploy", str(config), str(archives),
                   str(root / "receiver")]
            if authorized:
                cmd.append("--authorized-lab")
            child = subprocess.run(cmd, capture_output=True, text=True, timeout=15, env={
                **os.environ, "PATH": f"{binpath}:{os.environ['PATH']}",
                "TRACE": str(trace), "FAILED_PHASE": failure,
            })
            return child, trace.read_text().splitlines() if trace.exists() else []

    def test_mid_deploy_failure_keeps_progress_and_stops_before_glpi(self):
        p, calls = self.run_deploy("n8n")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(calls, ["core", "observability", "n8n"])
        receipt = json.loads(p.stderr.splitlines()[0])
        self.assertEqual(receipt["classification"], "V3_ENTERPRISE_LAB_DEPLOY_STOPPED")
        self.assertEqual((receipt["failed_phase"], receipt["exit_code"]), ("n8n", 31))
        self.assertEqual(receipt["command_succeeded"], ["core", "observability"])
        self.assertEqual(receipt["not_attempted"], ["glpi"])
        self.assertIs(receipt["automatic_retry"], False)
        self.assertIs(receipt["functional_qualification"], False)

    def test_core_failure_does_not_claim_any_module_started_successfully(self):
        p, calls = self.run_deploy("core")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(calls, ["core"])
        receipt = json.loads(p.stderr.splitlines()[0])
        self.assertEqual(receipt["command_succeeded"], [])
        self.assertEqual(receipt["not_attempted"], ["observability", "n8n", "glpi"])

    def test_success_and_scope_remain_unchanged(self):
        p, calls = self.run_deploy("")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(calls, ["core", "observability", "n8n", "glpi"])
        self.assertEqual(p.stderr, "")
        p, calls = self.run_deploy("", authorized=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(calls, [])
