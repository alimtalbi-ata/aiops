import unittest
from unittest.mock import patch, MagicMock
from types import SimpleNamespace
import named_e17_recovery_gate as gate

class AdmissionTests(unittest.TestCase):
    def test_exact_and_negative_admission(self):
        env = dict(GITHUB_ACTIONS="true", RUNNER_ENVIRONMENT="github-hosted",
                   GITHUB_REF_NAME=gate.BRANCH, E17_NAMED_RECOVERY="1")
        bom = dict(source_sha=gate.SOURCE, production_authorized=False)
        cold = dict(source_sha=gate.SOURCE, producer_run=gate.PRODUCER,
                    classification="V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY",
                    result="PASS", images=24, restored_manifests=24,
                    signature_verified=True, support_verified=True, sbom_verified=True,
                    receiver_daemon="receiver", producer_daemon="producer",
                    production_authorized=False)
        root = MagicMock()
        root.resolve.return_value = root
        root.stat.return_value = SimpleNamespace(st_uid=1000, st_mode=0o700)
        with patch.object(gate, "ROOT", root), patch.object(gate.os, "getuid", return_value=1000), patch.dict(gate.os.environ, env, clear=True):
            gate.admit(root, gate.PROJECT, bom, cold)
            for key, value in (("producer_run", 0), ("source_sha", "foreign"),
                               ("signature_verified", False), ("support_verified", False),
                               ("sbom_verified", False), ("images", 23),
                               ("receiver_daemon", "producer"), ("production_authorized", True)):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    gate.admit(root, gate.PROJECT, bom, dict(cold, **{key:value}))
            for key in env:
                with self.subTest(env=key), patch.dict(gate.os.environ, {key:"invalid"}), self.assertRaises(ValueError):
                    gate.admit(root, gate.PROJECT, bom, cold)
            with self.assertRaises(ValueError):
                gate.admit(root, "foreign", bom, cold)
            with patch.object(gate.os, "getuid", return_value=0), self.assertRaises(ValueError):
                gate.admit(root, gate.PROJECT, bom, cold)
            root.stat.return_value.st_mode = 0o755
            with self.assertRaises(ValueError):
                gate.admit(root, gate.PROJECT, bom, cold)

class DaemonTests(unittest.TestCase):
    def test_daemon(self):
        import json
        info = dict(ID="receiver", DockerRootDir=str(gate.ROOT / "docker-data"),
                    SecurityOptions=["name=seccomp,profile=builtin", "name=rootless"])
        cold = dict(receiver_daemon="receiver")
        def docker(*args):
            return json.dumps(info).encode()
        with patch.object(gate.os, "getuid", return_value=1000), patch.dict(gate.os.environ, {"DOCKER_HOST":"unix:///run/user/1000/docker.sock"}):
            gate.admit_daemon(docker, cold)
            for key, value in (("ID","foreign"), ("DockerRootDir","/var/lib/docker"), ("SecurityOptions",["name=seccomp"])):
                with self.subTest(key=key), patch.dict(info, {key:value}), self.assertRaises(ValueError):
                    gate.admit_daemon(docker, cold)
            with patch.dict(gate.os.environ, {"DOCKER_HOST":"unix:///var/run/docker.sock"}), self.assertRaises(ValueError):
                gate.admit_daemon(docker, cold)

if __name__ == "__main__":
    unittest.main()
