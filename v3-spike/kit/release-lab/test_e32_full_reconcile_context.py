"""Refuse foreign full24 input before the private writer can run."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import e32_full_reconcile_context as full
import e32_native_receiver_reconcile as native

SOURCE = "a" * 40
DAEMON = "current"
PINS = {"source_sha": SOURCE, "producer_checkout_sha": SOURCE, "producer_run": 123,
        "public_der_sha256": "key", "producer_daemon_id": "producer",
        "bom_sha256": "bom", "content_tar_sha256": "archive"}
CLAIM = {"classification": full.CLAIM, "source_sha": SOURCE, "producer_run": 123,
         "receiver_daemon": DAEMON, "expected_verdict": "RECOVERED", "bom_sha256": "bom",
         "archive_sha256": "archive", "action_execution_attested": False,
         "production_authorized": False}


class FullReconcileContextTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.pins = Path(self.temp.name) / "pins.json"
        self.pins.write_text(json.dumps(PINS))
        self.root = Path("/tmp/aiops-v3-rootless-ci")
        self.private = self.root / "e32-action-private.fixture"
        self.cold_docker = []
        def docker(*args):
            self.cold_docker.append(args)
            return DAEMON
        self.cold = SimpleNamespace(ROOT=self.root, SOURCE=SOURCE, PRODUCER_RUN=123, docker=docker)
        self.reader = SimpleNamespace(require_isolated_ci=lambda *args: None)

    def test_foreign_daemon_is_rejected_by_real_guard_before_writer(self):
        def read(path):
            self.assertEqual(path, self.root / "e32-action-claimed/tuple.json")
            return CLAIM | {"receiver_daemon": "foreign"}
        env = {"E32_SIGNED_EXPECTED_VERDICT":"RECOVERED","E32_SIGNED_EXPECTED_SOURCE_SHA":SOURCE,
               "E32_SIGNED_EXPECTED_PRODUCER_RUN":"123", "GITHUB_ACTIONS":"true",
               "RUNNER_ENVIRONMENT":"github-hosted","GITHUB_RUN_ATTEMPT":"1",
               "V3_ROOT":str(self.root),"DOCKER_HOST":"unix:///run/user/1000/docker.sock"}
        def rebind(root, private, _pins, claim, **kw):
            return actual(root, private, self.pins, claim, **kw)
        def local(*args):
            return str(self.root / "docker-data") if args[-1]=="{{.DockerRootDir}}" else "name=rootless"
        actual = full.load_full_context
        with patch.dict(native.os.environ, env, clear=True), patch.object(native.os,"getuid",return_value=1000), \
             patch.object(Path,"resolve",autospec=True,side_effect=lambda path,*a,**kw:path), \
             patch.object(Path,"stat",autospec=True,return_value=SimpleNamespace(st_uid=1000,st_mode=0o700)), \
             patch.object(native,"read",side_effect=read), patch.object(native,"docker",side_effect=local), \
             patch.object(full,"import_module",side_effect=(self.cold,self.reader)), \
             patch.object(full,"load_full_context",side_effect=rebind), patch.object(native,"exchange") as writer:
            with self.assertRaisesRegex(ValueError,"foreign full recipe claim"):
                native.run(self.root,self.private,profile="full24")
        writer.assert_not_called()
        self.assertEqual(self.cold_docker,[("info","--format","{{.ID}}")])

    def test_changed_plan_bytes_rejected_before_signed_readback(self):
        root=Path(self.temp.name)
        private=root/"e32-action-private.fixture"
        private.mkdir()
        (private/"plan.json").write_text("{}")
        self.cold.ROOT=root
        with patch.object(full,"import_module",side_effect=(self.cold,self.reader)):
            with self.assertRaisesRegex(ValueError,"plan changed"):
                full.load_full_context(root, private, self.pins, CLAIM | {"plan_sha256":"foreign"},
                                       source=SOURCE, producer=123, expected="RECOVERED")
        self.assertEqual(self.cold_docker,[("info","--format","{{.ID}}")])
