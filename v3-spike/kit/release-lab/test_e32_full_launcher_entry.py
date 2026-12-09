"""Check the launcher's mode routing with command stubs, no Docker daemon."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

LAUNCHER = Path(__file__).with_name("run_e32_signed_cache_action_ci.sh").resolve()


class TestLauncherEntry(unittest.TestCase):
    def invoke(self, *args, branch="archive/v3-full-enterprise-retained-receiver-prep-20261208"):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            script = {
                "id": "#!/bin/sh\necho 1000\n",
                "docker": """#!/bin/sh
case "$*" in
 'info --format {{.DockerRootDir}}') echo /tmp/aiops-v3-rootless-ci/docker-data ;;
 'info --format {{json .SecurityOptions}}') echo '["name=rootless"]' ;;
 *) exit 99 ;;
esac
""",
                "python3": '#!/bin/sh\nprintf "%s\\n" "$@"\n',
            }
            for name, body in script.items():
                p = root / name
                p.write_text(body)
                p.chmod(0o700)
            env = {"PATH": f"{d}:{os.defpath}", "GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted",
                   "GITHUB_RUN_ATTEMPT":"1", "V3_ROOT":"/tmp/aiops-v3-rootless-ci",
                   "DOCKER_HOST":"unix:///run/user/1000/docker.sock", "GITHUB_REPOSITORY":"alimtalbi-ata/aiops",
                   "GITHUB_REF_NAME":branch}
            return subprocess.run(["bash", LAUNCHER, *args], cwd=d, env=env, text=True, capture_output=True)

    def test_exact_mode_execs_only_the_preflight(self):
        r = self.invoke("--full24-preflight-only")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines(), ["-O", str(LAUNCHER.with_name("e32_full_launch_context.py"))])

    def test_other_branch_or_mode_stops_without_python(self):
        for r in (self.invoke("--full24-preflight-only", branch="other"),
                  self.invoke("--full24-preflight-only", "extra"), self.invoke("--full24-run")):
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(r.stdout, "")

    def test_no_option_still_uses_legacy_prerequisites(self):
        r = self.invoke()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("E32_SIGNED_EXPECTED_SOURCE_SHA", r.stderr)
        self.assertEqual(r.stdout, "")
