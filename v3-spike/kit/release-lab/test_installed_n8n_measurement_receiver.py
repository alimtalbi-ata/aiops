import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from full_enterprise_intake_profile import MEASUREMENT_BRANCH, READBACK_BRANCH, receiver_branch
from installed_n8n_measurement_receiver import measure_on_receiver

CID, IID, NID = "a"*64, "sha256:"+"b"*64, "c"*64
RUN, PROJECT = "RUN-"+"1"*16, "v3-full-technical-ci"


class ReceiverTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = {"V3_LAB_TOKEN": "f"*64, "V3_DB_PASSWORD": "never-forward"}
        self.name = PROJECT + "_backend"
        self.core = {"Id": CID, "Image": IID, "State": {"Running": True},
                     "NetworkSettings": {"Networks": {self.name: {"NetworkID": NID, "Aliases": ["core"]}}}}
        self.net = {"Id": NID, "Name": self.name, "Driver": "bridge", "Internal": True,
                    "Containers": {CID: {}}, "Labels": {"com.docker.compose.project": PROJECT}}
        self.calls = []
        self.timeout = False

    def execute(self, *args, **kw):
        self.calls.append(args)
        if args == ("inspect", CID):
            return json.dumps([self.core]).encode()
        if args == ("network", "inspect", self.name):
            return json.dumps([self.net]).encode()
        self.assertEqual(args[0], "run")
        self.assertEqual(args[args.index("--network")+1], NID)
        self.assertEqual(args[args.index("--pull")+1], "never")
        self.assertIn(IID, args)
        self.assertNotIn(self.env["V3_LAB_TOKEN"], args)
        self.assertNotIn("V3_DB_PASSWORD", args)
        self.assertNotIn("--publish", args)
        mount = args[args.index("--mount")+1]
        self.assertTrue(mount.endswith(",dst=/receiver,readonly"))
        self.mount = Path(mount.split(",")[1].removeprefix("src="))
        self.assertEqual(len(list((self.mount / "modules").iterdir())), 15)
        self.assertEqual(kw["timeout"], 45)
        if self.timeout:
            raise RuntimeError("timeout")
        return b'{"ok":true}'

    def measure(self):
        return measure_on_receiver(RUN, PROJECT, {"container_id": CID, "image_id": IID},
                                   self.root, self.execute, self.env)

    def test_exact_pins_run_once_and_remove_inputs(self):
        self.assertEqual(self.measure(), {"ok": True})
        self.assertEqual(len(self.calls), 3)
        self.assertFalse(self.mount.exists())

    def test_reject_external_network_without_launch(self):
        self.net["Internal"] = False
        with self.assertRaisesRegex(ValueError, "wrong private backend"):
            self.measure()
        self.assertEqual(len(self.calls), 2)

    def test_reject_changed_image_before_network_check(self):
        self.core["Image"] = "sha256:"+"0"*64
        with self.assertRaisesRegex(ValueError, "wrong live Core"):
            self.measure()
        self.assertEqual(len(self.calls), 1)

    def test_timeout_not_retried_and_remove_inputs(self):
        self.timeout = True
        with self.assertRaisesRegex(RuntimeError, "timeout"):
            self.measure()
        self.assertEqual(len(self.calls), 3)
        self.assertFalse(self.mount.exists())


class MeasurementProfileTest(unittest.TestCase):
    def test_measurement_requires_distinct_profile(self):
        args = SimpleNamespace(converged_enterprise=True, converged_intake_only=True)
        env = dict(GITHUB_REPOSITORY="alimtalbi-ata/aiops", GITHUB_REF_NAME=MEASUREMENT_BRANCH,
                   GITHUB_RUN_ATTEMPT="1", GITHUB_ACTIONS="true", RUNNER_ENVIRONMENT="github-hosted",
                   V3_FULL_INSTALLED_N8N_INTAKE="1", V3_FULL_INSTALLED_CORE_READBACK="1",
                   V3_FULL_INSTALLED_N8N_MEASUREMENT="1")
        self.assertEqual(receiver_branch(args, "other", env), MEASUREMENT_BRANCH)
        env["GITHUB_REF_NAME"] = READBACK_BRANCH
        with self.assertRaisesRegex(ValueError, "intake CI boundary"):
            receiver_branch(args, "other", env)
        env["V3_FULL_INSTALLED_N8N_MEASUREMENT"] = "0"
        self.assertEqual(receiver_branch(args, "other", env), READBACK_BRANCH)
