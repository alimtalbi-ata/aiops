import unittest
import subprocess
import hashlib
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch
import democtl


class DemoControllerTests(unittest.TestCase):
    def test_inventory(self):
        result = democtl.inventory()
        self.assertEqual(sum(m["images"] for m in result["modules"].values()), 11)
        self.assertFalse(result["production_authorized"])
        self.assertFalse(result["enterprise_interop_qualified"])

    def test_status_scoped(self):
        for module, data in democtl.MODULES.items():
            runner = Mock()
            runner.return_value.stdout = '{"State":"running"}\n'
            result = democtl.status(module, runner)
            runner.assert_called_once_with(
                ["docker", "ps", "-a", "--filter",
                 "label=com.docker.compose.project=" + data["project"],
                 "--format", "{{json .}}"], check=True,
                capture_output=True, text=True)
            self.assertEqual(result["containers"], [{"State": "running"}])

    @patch("novashop_demo_layout.prepare")
    def test_prepare_delegates_to_authenticated_layout(self, prepare):
        prepare.return_value = {"signed_archive_verified": True}
        args = ("bundle", "destination", "source", "producer", "key")
        self.assertEqual(democtl.prepare_novashop(*args), prepare.return_value)
        prepare.assert_called_once_with(*args)

    @patch("novashop_demo_layout.prepare", side_effect=ValueError("signature"))
    def test_prepare_rejects_invalid_signature(self, prepare):
        with self.assertRaisesRegex(ValueError, "signature"):
            democtl.prepare_novashop("bundle", "destination", "source", "producer", "key")

    def test_storage_verification_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "bundle"
            bundle.mkdir()
            key = Path(tmp) / "trusted.pem"
            key.touch()
            runner = Mock()
            result = democtl.verify_storage(bundle, key, runner)
            self.assertEqual(runner.call_count, 2)
            first, second = runner.call_args_list
            self.assertEqual(first.args[0], ["openssl", "pkeyutl", "-verify",
                "-rawin", "-pubin", "-inkey", str(key.resolve()), "-in",
                "SHA256SUMS", "-sigfile", "SHA256SUMS.sig"])
            self.assertEqual(second.args[0], ["sha256sum", "--strict", "-c", "SHA256SUMS"])
            for call in (first, second):
                self.assertEqual(call.kwargs["cwd"], bundle.resolve())
                self.assertTrue(call.kwargs["check"])
            self.assertTrue(result["signature_and_checksums_verified"])
            self.assertFalse(result["runtime_qualified"])
            self.assertFalse(result["production_authorized"])

    def test_storage_invalid_signature_stops_before_checksums(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp) / "trusted.pem"
            key.touch()
            runner = Mock(side_effect=subprocess.CalledProcessError(1, "openssl"))
            with self.assertRaises(subprocess.CalledProcessError):
                democtl.verify_storage(tmp, key, runner)
            runner.assert_called_once()

    def test_storage_invalid_checksum_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp) / "trusted.pem"
            key.touch()
            runner = Mock(side_effect=[None, subprocess.CalledProcessError(1, "sha256sum")])
            with self.assertRaises(subprocess.CalledProcessError):
                democtl.verify_storage(tmp, key, runner)
            self.assertEqual(runner.call_count, 2)

    def test_storage_real_crypto_and_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = root / "bundle"
            bundle.mkdir()
            private = root / "private.pem"
            public = root / "public.pem"
            subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519",
                            "-out", str(private)], check=True, capture_output=True)
            subprocess.run(["openssl", "pkey", "-in", str(private), "-pubout",
                            "-out", str(public)], check=True, capture_output=True)
            payload = bundle / "fixture.bin"
            payload.write_bytes(b"demo fixture")
            manifest = bundle / "SHA256SUMS"
            manifest.write_text(hashlib.sha256(payload.read_bytes()).hexdigest()
                                + "  fixture.bin\n")
            subprocess.run(["openssl", "pkeyutl", "-sign", "-rawin",
                            "-inkey", str(private), "-in", str(manifest),
                            "-out", str(bundle / "SHA256SUMS.sig")],
                           check=True, capture_output=True)
            self.assertTrue(democtl.verify_storage(bundle, public)
                            ["signature_and_checksums_verified"])
            payload.write_bytes(b"tampered fixture")
            with self.assertRaises(subprocess.CalledProcessError):
                democtl.verify_storage(bundle, public)
            payload.write_bytes(b"demo fixture")
            manifest.write_text(manifest.read_text() + "\n")
            with self.assertRaises(subprocess.CalledProcessError):
                democtl.verify_storage(bundle, public)

    def test_storage_lifecycle_signed_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = root / "bundle"
            bundle.mkdir()
            key = root / "trusted.pem"
            key.touch()
            names = ("addonctl.sh", "compose.yml", "compose.mock.yml",
                     "compose.observer.yml", "compose.offline.yml",
                     "images.tar", "image-ids.txt")
            lines = []
            for name in names:
                (bundle / name).write_bytes(name.encode())
                lines.append(hashlib.sha256(name.encode()).hexdigest() + "  " + name)
            (bundle / "SHA256SUMS").write_text("\n".join(lines) + "\n")
            for action in ("install", "stop", "remove"):
                runner = Mock()
                result = democtl.storage_lifecycle(action, bundle, key, runner)
                self.assertEqual(runner.call_count, 3)
                self.assertEqual(runner.call_args.args[0],
                                 ["bash", str(bundle / "addonctl.sh"), action])
                self.assertEqual(runner.call_args.kwargs["env"],
                                 {"PATH": "/usr/bin:/bin", "DEMO_TRUSTED_PUBLIC_KEY": str(key)})
                self.assertFalse(result["production_authorized"])
            (bundle / "addonctl.sh").write_text("tampered")
            runner = Mock()
            with self.assertRaises(ValueError):
                democtl.storage_lifecycle("install", bundle, key, runner)
            self.assertEqual(runner.call_count, 2)
            (bundle / "SHA256SUMS").write_text("\n".join(lines[1:]) + "\n")
            runner = Mock()
            with self.assertRaises(ValueError):
                democtl.storage_lifecycle("remove", bundle, key, runner)
            self.assertEqual(runner.call_count, 2)

    def test_storage_lifecycle_rejects_internal_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp) / "key.pem"
            key.touch()
            runner = Mock()
            with self.assertRaises(ValueError):
                democtl.storage_lifecycle("install", tmp, key, runner)
            runner.assert_not_called()

    def test_unknown_module_rejected_before_docker(self):
        runner = Mock()
        with self.assertRaises(KeyError):
            democtl.status("enterprise", runner)
        runner.assert_not_called()


if __name__ == "__main__":
    unittest.main()
