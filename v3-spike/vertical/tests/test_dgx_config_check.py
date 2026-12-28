import subprocess
import sys
import unittest
from unittest.mock import patch
import e36_config_check as check


class ConfigCheck(unittest.TestCase):
    def test_compare(self):
        def fake(*args, source):
            return subprocess.check_output([sys.executable, "-I", "-B", "-c", args[-1]],
                env={"AIOPS_INTERNAL_TOKEN": args[2]}, input=source, text=True)
        with patch.object(check, "docker", side_effect=fake), patch("builtins.print") as log:
            self.assertTrue(check.same_config("a"*64, "a"*64))
            self.assertFalse(check.same_config("a"*64, "b"*64))
            log.assert_not_called()

    def test_empty_proof_fails(self):
        with patch.object(check, "docker", return_value=""):
            with self.assertRaises(ValueError):
                check.same_config("left", "right")
