import subprocess
import unittest
from unittest.mock import Mock, patch

from pocctl import CapacityActivationError, resume_for_cli
from poc_capacity_prepare_smoke import cli


class ResumeTests(unittest.TestCase):
    def test_stage_redacted(self):
        for error, suffix in ((ValueError("private"), "CONTRACT"),
                              (OSError("private"), "IO"),
                              (subprocess.TimeoutExpired("private", 1), "TIMEOUT"),
                              (subprocess.CalledProcessError(1, ["private"]), "PROCESS")):
            ctl = Mock()
            def fail():
                ctl._resume_stage = "HEALTH"
                raise error
            ctl.capacity_resume.side_effect = fail
            with self.assertRaisesRegex(CapacityActivationError, "^CAPACITY_RESUME_HEALTH_"+suffix+"$"):
                resume_for_cli(ctl, reopen=False)
            ctl.capacity_resume.assert_called_once()

    def test_no_untrusted_stage(self):
        ctl = Mock()
        def fail():
            ctl._resume_stage = "PRIVATE"
            raise ValueError("private")
        ctl.capacity_reopen.side_effect = fail
        with self.assertRaisesRegex(CapacityActivationError, "^CAPACITY_REOPEN_UNKNOWN_CONTRACT$"):
            resume_for_cli(ctl, reopen=True)

    def test_existing_collision_code(self):
        ctl = Mock()
        ctl.capacity_resume.side_effect = CapacityActivationError("CAPACITY_RESUME_CONSOLE_PORT_COLLISION")
        with self.assertRaisesRegex(CapacityActivationError, "^CAPACITY_RESUME_CONSOLE_PORT_COLLISION$"):
            resume_for_cli(ctl, reopen=False)

    def test_replay_unexpected_success(self):
        with patch("poc_capacity_prepare_smoke.subprocess.run", return_value=Mock(returncode=0)):
            with self.assertRaisesRegex(ValueError, "^CAPACITY_RESUME_REPLAY_ACCEPTED$"):
                cli(Mock(), "capacity-resume", 2)

    def test_diagnostic_propagates(self):
        code = "CAPACITY_RESUME_IDENTITY_CONTRACT"
        proc = Mock(returncode=2, stderr="POC command failed: "+code+"\n", stdout="")
        with patch("poc_capacity_prepare_smoke.subprocess.run", return_value=proc):
            with self.assertRaisesRegex(ValueError, "^"+code+"$"):
                cli(Mock(), "capacity-resume")
