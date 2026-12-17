import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import gamma_v2_upgrade_live as live

class LiveTests(unittest.TestCase):
    @patch.object(live, "docker")
    def test_exact_scope(self, docker):
        live.switch(Path("/current"), Path("/target"))
        args = docker.call_args.args
        self.assertEqual(set(args[-7:]), live.CHANGED_ACTIVE)
        self.assertIn("--no-deps", args)
        self.assertIn("--no-build", args)
        self.assertEqual(args[args.index("--pull")+1], "never")
        self.assertIn("/target/receiver-inbox/bundle/compose.yml", args)
        self.assertIn("/current/base-v3-lab-enterprise/lab.env", args)
        self.assertNotIn("down", args)

    def test_happy_path(self):
        recover = Mock()
        self.assertEqual(live.attempt(Mock(), lambda: 1, recover), 1)
        recover.assert_not_called()

    def test_partial_switch(self):
        recover = Mock()
        with self.assertRaisesRegex(SystemExit, "recovery verified"):
            live.attempt(Mock(side_effect=RuntimeError()), Mock(), recover)
        recover.assert_called_once()

    def test_health_failure(self):
        recover = Mock()
        with self.assertRaisesRegex(SystemExit, "recovery verified"):
            live.attempt(Mock(), Mock(side_effect=ValueError()), recover)
        recover.assert_called_once()

    def test_failed_rollback(self):
        failure = Mock(side_effect=ValueError())
        with self.assertRaisesRegex(SystemExit, "NOT verified"):
            live.attempt(Mock(), failure, failure)

    @patch.object(live, "compare")
    def test_unchanged_db(self, compare):
        before = {"services": {k:dict(id=k,health="healthy") for k in live.SERVICES}}
        after = {"services": {k:dict(id=k,health="healthy") for k in live.SERVICES}}
        after["services"]["gamma"]["id"] = "new"
        live.continuity(before, after)
        after["services"]["postgres"]["id"] = "wrong"
        with self.assertRaises(ValueError):
            live.continuity(before, after)

    @patch.object(live.subprocess, "run")
    def test_http_failure(self, run):
        run.return_value = Mock(returncode=0, stdout=b"500")
        with patch.object(live.time, "sleep"), self.assertRaises(ValueError):
            live.consoles()
