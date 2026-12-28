import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

import e36_lab_identity as identity
import e36_catalog_trial as trial


class State(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.state = self.root / ("base-" + identity.PROJECT)
        self.state.mkdir(mode=0o700)
        self.bundle = self.state / "bundle"
        self.bundle.mkdir()
        self.binding = self.state / "binding.json"
        self.secret = self.state / "lab.env"
        self.binding.write_text(json.dumps(dict(project=identity.PROJECT, daemon="engine",
                                               source_sha="a"*40, bom_sha256="sha256:"+"b"*64)))
        self.binding.chmod(0o600)
        self.secret.write_text("V3_DB_PASSWORD=" + "c"*48 + "\nV3_LAB_TOKEN=" + "d"*64 + "\n")
        self.secret.chmod(0o600)

    def read(self):
        return identity.token_from_state(self.bundle, "engine", os.getuid())

    def test_existing_lifecycle_state(self):
        self.assertEqual(self.read(), "d"*64)

    def test_wrong_daemon(self):
        with self.assertRaises(identity.IdentityUnavailable):
            identity.token_from_state(self.bundle, "foreign", os.getuid())

    def test_wrong_permissions(self):
        self.secret.chmod(0o644)
        with self.assertRaises(identity.IdentityUnavailable):
            self.read()

    def test_duplicate_or_shell_syntax(self):
        self.secret.write_text(self.secret.read_text() + "V3_LAB_TOKEN=$(false)\n")
        with self.assertRaises(identity.IdentityUnavailable):
            self.read()

    def test_symlink_refused(self):
        target = self.root / "other.env"
        self.secret.rename(target)
        self.secret.symlink_to(target)
        with self.assertRaises(OSError):
            self.read()

    def test_missing_secret(self):
        self.secret.unlink()
        with self.assertRaises(OSError):
            self.read()

    def test_foreign_project(self):
        data = json.loads(self.binding.read_text())
        data["project"] = "v3-lab-foreign"
        self.binding.write_text(json.dumps(data))
        with self.assertRaises(identity.IdentityUnavailable):
            self.read()

    def test_discovery_uses_metadata_only(self):
        role = lambda name: json.dumps({
            "com.docker.compose.project": identity.PROJECT,
            "com.docker.compose.service": name,
            "com.docker.compose.project.working_dir": str(self.bundle)})
        uid = 1000
        with patch.object(identity.os, "getuid", return_value=uid), \
             patch.object(identity.Path, "stat", return_value=Mock(st_mode=0o140600, st_uid=uid)), \
             patch.object(identity, "docker", side_effect=[
                 "unix:///run/user/1000/docker.sock", '["name=rootless"]', "engine",
                 role("gamma"), role("core")]) as docker, \
             patch.object(identity, "token_from_state", return_value="d"*64) as read:
            self.assertEqual(identity.resolve(), "d"*64)
            read.assert_called_once_with(self.bundle, "engine", uid)
            self.assertTrue(all(".Config.Env" not in str(c) for c in docker.call_args_list))

    def test_foreign_context_denied_before_state_read(self):
        with patch.object(identity.os, "getuid", return_value=1000), \
             patch.object(identity.Path, "stat", return_value=Mock(st_mode=0o140600, st_uid=1000)), \
             patch.object(identity, "docker", return_value="tcp://foreign:2375"), \
             patch.object(identity, "token_from_state") as read:
            with self.assertRaisesRegex(identity.IdentityUnavailable, "^E36_LAB_IDENTITY_UNAVAILABLE$"):
                identity.resolve()
            read.assert_not_called()


class EntryPoint(unittest.TestCase):
    def test_no_interactive_or_env_token(self):
        with patch.dict(os.environ, {"E36_LAB_TOKEN": "f"*64}), \
             patch.object(trial, "resolve", return_value="d"*64), \
             patch.object(trial, "trial") as run:
            trial.main()
            run.assert_called_once_with("d"*64)

    def test_identity_failure_no_candidate(self):
        with patch.object(trial, "resolve", side_effect=identity.IdentityUnavailable("private")), \
             patch.object(trial, "trial") as run:
            with self.assertRaisesRegex(SystemExit, "^E36_LAB_IDENTITY_UNAVAILABLE$"):
                trial.main()
            run.assert_not_called()
