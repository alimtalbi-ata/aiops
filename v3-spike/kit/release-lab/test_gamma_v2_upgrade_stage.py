import json
import unittest
from unittest.mock import patch
import gamma_v2_upgrade_stage as stage

CID = "a"*64

class StageTests(unittest.TestCase):
    def setUp(self):
        self.images = {k: dict(reference="repo/"+k+"@sha256:"+"b"*64, manifest_digest=k,
                               engine_image_id=k) for k in stage.CHANGED_ACTIVE | {"glpi"}}

    @patch.object(stage, "docker")
    def test_public_port_rejected(self, docker):
        docker.return_value = json.dumps([{"State":{"Running": True}, "NetworkSettings":{
            "Ports":{"5000/tcp":[{"HostIp":"0.0.0.0","HostPort":"15080"}]}}}])
        with self.assertRaises(ValueError):
            stage.ready(CID)

    @patch.object(stage, "docker")
    def test_foreign_image(self, docker):
        docker.return_value = json.dumps([{"Id":"other"}])
        with self.assertRaises(ValueError):
            stage.check_image(self.images["gamma"])

    @patch.object(stage, "docker")
    @patch.object(stage, "verify", side_effect=ValueError("digest"))
    def test_no_write_before_verify(self, verify, docker):
        with self.assertRaises(ValueError):
            stage.stage(None, "bom", self.images)
        docker.assert_not_called()

    @patch.object(stage, "verify")
    @patch.object(stage, "ready")
    @patch.object(stage, "docker", return_value=CID)
    @patch.object(stage, "restore")
    def test_cleanup_on_mismatch(self, restore, docker, ready, verify):
        restore.return_value = {"manifests": {}}
        with self.assertRaises(ValueError):
            stage.stage(None, "bom", self.images)
        docker.assert_called_with("rm", "-fv", CID)
        self.assertEqual(docker.call_count, 2)

    @patch.object(stage, "verify")
    @patch.object(stage, "ready")
    @patch.object(stage, "docker", return_value=CID)
    @patch.object(stage, "restore")
    @patch.object(stage, "check_image")
    def test_only_active_delta(self, check, restore, docker, ready, verify):
        restore.return_value = {"manifests": {k:k for k in self.images}}
        stage.stage(None, "bom", self.images)
        calls = docker.call_args_list
        self.assertIn("127.0.0.1:15080:5000", calls[0].args)
        self.assertEqual([x.args[-1] for x in calls if x.args[0]=="pull"],
                         [self.images[k]["reference"] for k in sorted(stage.CHANGED_ACTIVE)])
        self.assertEqual(check.call_count, 7)
        docker.assert_called_with("rm", "-fv", CID)
