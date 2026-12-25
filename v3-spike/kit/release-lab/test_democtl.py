import unittest
import json
import subprocess
import hashlib
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch
import democtl


class DemoControllerTests(unittest.TestCase):
    def test_catalog_delegates_to_existing_viewer(self):
        import sys
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            viewer = root / "serve_storage_catalog.py"
            viewer.write_text("# viewer")
            runner = Mock()
            democtl.serve_catalog(root, 18084, runner)
            runner.assert_called_once_with(
                [sys.executable, str(viewer), "--directory", str(root),
                 "--port", "18084"], check=True)

    def test_catalog_missing_viewer_or_invalid_port(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = Mock()
            with self.assertRaises(ValueError):
                democtl.serve_catalog(root, runner=runner)
            (root / "serve_storage_catalog.py").write_text("# viewer")
            with self.assertRaises(ValueError):
                democtl.serve_catalog(root, 80, runner)
            runner.assert_not_called()

    def test_status_all_scoped_and_redacted(self):
        runner = Mock()
        runner.side_effect = [
            Mock(stdout='{"State":"running","Names":"private"}\n'),
            Mock(stdout='{"State":"exited"}\n{"State":"running"}\n'),
        ]
        result = democtl.status_all(runner)
        self.assertEqual(result["modules"]["novashop"]["containers"], 1)
        self.assertEqual(result["modules"]["storage"]["running"], 1)
        self.assertEqual(result["modules"]["storage"]["containers"], 2)
        self.assertNotIn("private", json.dumps(result))
        self.assertFalse(result["production_authorized"])
        self.assertFalse(result["runtime_qualified"])
        self.assertEqual(runner.call_count, 2)
        for call, module in zip(runner.call_args_list, sorted(democtl.MODULES)):
            self.assertEqual(call.args[0][:3], ["docker", "ps", "-a"])
            self.assertIn("label=com.docker.compose.project=" +
                          democtl.MODULES[module]["project"], call.args[0])

    def test_status_all_fails_closed(self):
        runner = Mock(side_effect=subprocess.CalledProcessError(1, "docker"))
        with self.assertRaises(subprocess.CalledProcessError):
            democtl.status_all(runner)
        runner.assert_called_once()

    def test_recover_plan_preserves_partial_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = Path(tmp) / "install-state.json"
            original = json.dumps({"state": "partial-failure-inspect-before-retry",
                                   "production_authorized": False})
            journal.write_text(original)
            runner = Mock()
            runner.return_value.stdout = ""
            result = democtl.recover_plan(tmp, runner)
            self.assertEqual(result["journal_state"], "partial-failure-inspect-before-retry")
            self.assertFalse(result["retry_authorized"])
            self.assertFalse(result["docker_mutated"])
            self.assertEqual(journal.read_text(), original)
            self.assertEqual(runner.call_count, 2)

    def test_recover_plan_rejects_unsafe_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = Path(tmp) / "install-state.json"
            runner = Mock()
            for record in ({"state": "unknown", "production_authorized": False},
                           {"state": "storage-starting", "production_authorized": True}):
                journal.write_text(json.dumps(record))
                with self.assertRaises(ValueError):
                    democtl.recover_plan(tmp, runner)
            journal.unlink()
            journal.symlink_to(Path(tmp) / "missing")
            with self.assertRaises(ValueError):
                democtl.recover_plan(tmp, runner)
            runner.assert_not_called()

    def test_lifecycle_all_order(self):
        for action in ("stop", "remove"):
            with patch.multiple(democtl, validate_novashop_lifecycle_inputs=Mock(),
                                validate_storage_lifecycle_inputs=Mock(),
                                novashop_lifecycle=Mock(), storage_lifecycle=Mock(),
                                status_all=Mock(return_value={"modules": {}})):
                trace = Mock()
                for name in ("validate_novashop_lifecycle_inputs",
                             "validate_storage_lifecycle_inputs", "novashop_lifecycle",
                             "storage_lifecycle", "status_all"):
                    trace.attach_mock(getattr(democtl, name), name)
                runner = Mock()
                result = democtl.lifecycle_all(action, "bundle", "key", "dest", runner)
                self.assertEqual([c[0] for c in trace.mock_calls],
                    ["validate_novashop_lifecycle_inputs", "validate_storage_lifecycle_inputs",
                     "novashop_lifecycle", "storage_lifecycle", "status_all"])
                self.assertFalse(result["volumes_deleted"])
                self.assertFalse(result["production_authorized"])

    def test_lifecycle_all_preflight_failure_no_mutation(self):
        with patch("democtl.validate_novashop_lifecycle_inputs"), \
             patch("democtl.validate_storage_lifecycle_inputs", side_effect=ValueError("signature")), \
             patch("democtl.novashop_lifecycle") as nova, \
             patch("democtl.storage_lifecycle") as storage:
            with self.assertRaises(ValueError):
                democtl.lifecycle_all("remove", "bundle", "key", "dest", Mock())
            nova.assert_not_called()
            storage.assert_not_called()

    def test_rootless_environment(self):
        with patch.dict("os.environ", {"DOCKER_HOST": "unix:///run/user/1001/docker.sock",
                "GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted"}, clear=True):
            with patch("os.getuid", return_value=1001):
                env = democtl.docker_environment()
                self.assertEqual(env["DOCKER_HOST"], "unix:///run/user/1001/docker.sock")
                self.assertEqual(env["XDG_RUNTIME_DIR"], "/run/user/1001")
                runner = Mock()
                runner.return_value.stdout = ""
                democtl.status("storage", runner)
                self.assertEqual(runner.call_args.kwargs["env"], env)

    def test_reject_foreign_docker_endpoints(self):
        for host in ("tcp://127.0.0.1:2375", "unix:///var/run/docker.sock",
                     "unix:///run/user/1002/docker.sock"):
            with patch.dict("os.environ", {"DOCKER_HOST": host,
                    "GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted"}, clear=True):
                with patch("os.getuid", return_value=1001):
                    runner = Mock()
                    with self.assertRaises(ValueError):
                        democtl.status("storage", runner)
                    runner.assert_not_called()

    def test_explicit_socket_outside_hosted_lab_rejected(self):
        with patch.dict("os.environ", {"DOCKER_HOST": "unix:///run/user/1001/docker.sock"}, clear=True):
            with patch("os.getuid", return_value=1001):
                with self.assertRaises(ValueError):
                    democtl.docker_environment()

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
                capture_output=True, text=True, env=democtl.docker_environment())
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

    def test_storage_lifecycle_reports_failure_without_raw_output_or_retry(self):
        for stderr, label in (("no space left on device secret-token", "DISK_EXHAUSTED"),
                              ("private unexpected detail", "UNCLASSIFIED")):
            with self.subTest(label=label), \
                 patch.object(democtl, "validate_storage_lifecycle_inputs",
                              return_value=(Path("/bundle"), Path("/trusted.pem"))):
                runner = Mock(side_effect=subprocess.CalledProcessError(
                    1, "addonctl", output="Signature Verified Successfully\\nLoaded image: private",
                    stderr=stderr))
                with self.assertRaises(RuntimeError) as error:
                    democtl.storage_lifecycle("install", "/bundle", "/trusted.pem", runner)
                message = str(error.exception)
                self.assertIn("diagnostics=" + label, message)
                self.assertIn("signature_message=True; image_load_message=True", message)
                self.assertNotIn("private", message)
                self.assertNotIn("secret-token", message)
                runner.assert_called_once()

    def test_storage_readback_diff_is_redacted(self):
        for header, expected in (("1c1", "IMAGE_READBACK_DIFF"),
                                 ("2,3d1", "IMAGE_READBACK_DIFF"),
                                 ("0a1,2", "IMAGE_READBACK_DIFF"),
                                 ("ordinary 1c1 text", "UNCLASSIFIED")):
            with self.subTest(header=header), patch.object(
                    democtl, "validate_storage_lifecycle_inputs",
                    return_value=(Path("/bundle"), Path("/trusted.pem"))):
                runner = Mock(side_effect=subprocess.CalledProcessError(
                    1, "addonctl", output="Loaded image: private\n" + header +
                    "\n< private-id\n> other-id\n", stderr=""))
                with self.assertRaises(RuntimeError) as error:
                    democtl.storage_lifecycle("install", "/bundle", "/trusted.pem", runner)
                self.assertIn("diagnostics=" + expected + ";", str(error.exception))
                self.assertNotIn("private", str(error.exception))
                self.assertNotIn("other-id", str(error.exception))
                runner.assert_called_once()

    def test_storage_lifecycle_rejects_internal_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp) / "key.pem"
            key.touch()
            runner = Mock()
            with self.assertRaises(ValueError):
                democtl.storage_lifecycle("install", tmp, key, runner)
            runner.assert_not_called()

    @patch.dict("os.environ", {"RUNNER_ENVIRONMENT": "github-hosted"})
    def test_novashop_lifecycle_preserves_volumes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            compose = root / "compose"
            compose.mkdir()
            raw = b'{"name":"aiops-demo-novashop"}'
            (compose / "compose.json").write_bytes(raw)
            (compose / ".env").touch()
            (compose / "receipt.json").write_text(json.dumps({
                "project": "aiops-demo-novashop",
                "compose_sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
                "env_sha256": "sha256:" + hashlib.sha256(b"").hexdigest()}))
            for action, expected in (("stop", "stop"), ("remove", "down")):
                runner = Mock()
                result = democtl.novashop_lifecycle(action, root, runner)
                runner.assert_called_once()
                command = runner.call_args.args[0]
                self.assertEqual(command[:4], ["docker", "compose", "-p", "aiops-demo-novashop"])
                self.assertEqual(command[-1], expected)
                self.assertNotIn("-v", command)
                self.assertNotIn("--volumes", command)
                self.assertFalse(result["volumes_deleted"])
            (compose / ".env").write_text("UNEXPECTED=1\n")
            runner = Mock()
            with self.assertRaisesRegex(ValueError, "Environment receipt mismatch"):
                democtl.novashop_lifecycle("remove", root, runner)
            runner.assert_not_called()
            (compose / ".env").write_bytes(b"")
            (compose / "compose.json").write_text("{}")
            runner = Mock()
            with self.assertRaises(ValueError):
                democtl.novashop_lifecycle("remove", root, runner)
            runner.assert_not_called()

    def test_novashop_start_rejects_modified_env_before_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            compose = root / "compose"
            compose.mkdir()
            raw = b'{"name":"aiops-demo-novashop"}'
            (compose / "compose.json").write_bytes(raw)
            (compose / ".env").write_text("ALTERED=1\\n")
            (compose / "receipt.json").write_text(json.dumps({
                "project": "aiops-demo-novashop",
                "compose_sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
                "env_sha256": "sha256:" + hashlib.sha256(b"").hexdigest()}))
            runner = Mock()
            runner.return_value.stdout = ""
            with self.assertRaisesRegex(ValueError, "Environment receipt mismatch"):
                democtl.start_prepared_novashop(root, runner)
            self.assertEqual(runner.call_count, 1)  # read-only status, no OCI import

    def test_novashop_start_rejects_foreign_compose_project_before_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            compose = root / "compose"
            compose.mkdir()
            raw = b'{"name":"aiops-enterprise"}'
            (compose / "compose.json").write_bytes(raw)
            (compose / ".env").write_bytes(b"")
            (compose / "receipt.json").write_text(json.dumps({
                "project": "aiops-demo-novashop",
                "compose_sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
                "env_sha256": "sha256:" + hashlib.sha256(b"").hexdigest()}))
            runner = Mock()
            runner.return_value.stdout = ""
            with self.assertRaisesRegex(ValueError, "Unexpected NovaShop Compose project"):
                democtl.start_prepared_novashop(root, runner)
            self.assertEqual(runner.call_count, 1)  # status only, no import

    @patch.dict("os.environ", {"RUNNER_ENVIRONMENT": "github-hosted"})
    def test_novashop_install_refuses_existing_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = Mock()
            runner.return_value.stdout = '{"State":"running"}'
            with self.assertRaisesRegex(ValueError, "Existing NovaShop"):
                democtl.install_novashop(tmp, Path(tmp) / "new", "source", "producer", "key", runner)
            runner.assert_called_once()
            self.assertFalse((Path(tmp) / "new").exists())

    @patch.dict("os.environ", {"RUNNER_ENVIRONMENT": "self-hosted"})
    def test_novashop_mutations_refuse_non_lab(self):
        runner = Mock()
        with self.assertRaises(ValueError):
            democtl.install_novashop("bundle", "new", "source", "producer", "key", runner)
        with self.assertRaises(ValueError):
            democtl.novashop_lifecycle("remove", "new", runner)
        runner.assert_not_called()

    @patch.dict("os.environ", {"RUNNER_ENVIRONMENT": "github-hosted"})
    def test_preflight_rejects_tampered_env_before_compose(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "storage").mkdir()
            (root / "external-key").write_text("fixture")
            compose = root / "prepared" / "compose"
            def render(*args, **kwargs):
                compose.mkdir(parents=True)
                raw = b'{"name":"aiops-demo-novashop"}'
                (compose / "compose.json").write_bytes(raw)
                (compose / ".env").write_text("TAMPERED=1")
                (compose / "receipt.json").write_text(json.dumps({
                    "project": "aiops-demo-novashop",
                    "compose_sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
                    "env_sha256": "sha256:" + hashlib.sha256(b"").hexdigest()}))
                return {}
            runner = Mock()
            with patch.object(democtl, "status", return_value={"containers": []}), \
                 patch.object(democtl, "validate_storage_lifecycle_inputs"), \
                 patch.object(democtl, "prepare_novashop", return_value={}), \
                 patch.object(democtl, "render_novashop", side_effect=render):
                with self.assertRaisesRegex(ValueError, "NovaShop preflight receipt mismatch"):
                    democtl.preflight_all(root / "storage", root / "external-key",
                                          root, root / "prepared", "source", "producer", "key", runner)
            runner.assert_not_called()

    @patch.dict("os.environ", {"RUNNER_ENVIRONMENT": "github-hosted"})
    def test_preflight_rejects_foreign_novashop_project_before_compose(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "storage").mkdir()
            (Path(tmp) / "external-key").write_text("fixture")
            root = Path(tmp) / "prepared"
            compose = root / "compose"
            def render(*args, **kwargs):
                compose.mkdir(parents=True)
                raw = b'{"name":"aiops-enterprise"}'
                (compose / "compose.json").write_bytes(raw)
                (compose / ".env").write_bytes(b"")
                (compose / "receipt.json").write_text(json.dumps({
                    "project": "aiops-demo-novashop",
                    "compose_sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
                    "env_sha256": "sha256:" + hashlib.sha256(b"").hexdigest()}))
                return {}
            runner = Mock()
            runner.return_value.stdout = ""
            with patch.object(democtl, "status", return_value={"containers": []}), \
                 patch.object(democtl, "validate_storage_lifecycle_inputs"), \
                 patch.object(democtl, "prepare_novashop", return_value={}), \
                 patch.object(democtl, "render_novashop", side_effect=render):
                with self.assertRaisesRegex(ValueError, "Unexpected NovaShop Compose project"):
                    democtl.preflight_all(Path(tmp) / "storage", Path(tmp) / "external-key", tmp, root, "source", "producer", "key", runner)
            runner.assert_not_called()

    @patch.object(democtl, "check_enterprise_contract", return_value={"compatible": True})
    def test_install_all_order_and_failure_journal(self, compatibility):
        for fail in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "new"
                calls = []
                def preflight(*args):
                    calls.append("preflight")
                    root.mkdir()
                def storage(*args):
                    calls.append("storage")
                def nova(*args):
                    calls.append("novashop")
                    if fail:
                        raise RuntimeError("fixture failure")
                with patch.object(democtl, "preflight_all", side_effect=preflight), \
                     patch.object(democtl, "status", return_value={"containers": []}), \
                     patch.object(democtl, "storage_lifecycle", side_effect=storage), \
                     patch.object(democtl, "start_prepared_novashop", side_effect=nova):
                    args = ("storage", "key", "nova", root, "source", "producer", "sha")
                    if fail:
                        with self.assertRaises(RuntimeError):
                            democtl.install_all(*args, enterprise_contract="contract.json")
                    else:
                        result = democtl.install_all(*args, enterprise_contract="contract.json")
                        self.assertFalse(result["production_authorized"])
                self.assertEqual(calls, ["preflight", "storage", "novashop"])
                journal = json.loads((root / "install-state.json").read_text())
                self.assertEqual(journal["state"], "partial-failure-inspect-before-retry"
                                 if fail else "both-start-commands-completed")

    @patch.object(democtl, "check_enterprise_contract", return_value={"compatible": True})
    def test_install_all_storage_status_failure_is_journaled(self, compatibility):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "demo"
            def preflight(*args):
                root.mkdir()
            with patch.object(democtl, "preflight_all", side_effect=preflight), \
                 patch.object(democtl, "status", return_value={"containers": [{"ID": "existing"}]}), \
                 patch.object(democtl, "storage_lifecycle") as storage:
                with self.assertRaisesRegex(ValueError, "Existing Storage project"):
                    democtl.install_all("storage", "key", "nova", root,
                                        "source", "producer", "sha",
                                        enterprise_contract="contract.json")
                storage.assert_not_called()
            journal = json.loads((root / "install-state.json").read_text())
            self.assertEqual(journal["state"], "partial-failure-inspect-before-retry")

    @patch.object(democtl, "check_enterprise_contract", return_value={"compatible": True})
    def test_install_all_preflight_failure_blocks_mutations(self, compatibility):
        with patch.object(democtl, "preflight_all", side_effect=ValueError("signature")), \
             patch.object(democtl, "storage_lifecycle") as storage, \
             patch.object(democtl, "start_prepared_novashop") as nova:
            with self.assertRaisesRegex(ValueError, "signature"):
                democtl.install_all("storage", "key", "nova", "new", "source", "producer", "sha", enterprise_contract="contract.json")
            storage.assert_not_called()
            nova.assert_not_called()

    @patch.object(democtl, "check_enterprise_contract", return_value={"compatible": True})
    def test_install_all_refuses_journal_created_during_preflight(self, compatibility):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "demo"
            root.mkdir()
            journal = root / "install-state.json"
            def raced_preflight(*args, **kwargs):
                journal.write_text("external-journal")
            with patch.object(democtl, "preflight_all", side_effect=raced_preflight), \
                 patch.object(democtl, "storage_lifecycle") as storage:
                with self.assertRaises(FileExistsError):
                    democtl.install_all("storage", "key", "nova", root,
                                        "source", "producer", "sha",
                                        enterprise_contract="contract.json")
                storage.assert_not_called()
            self.assertEqual(journal.read_text(), "external-journal")

    @patch.object(democtl, "check_enterprise_contract", return_value={"compatible": True})
    def test_install_all_refuses_replaced_journal_before_novashop(self, compatibility):
        for kind in ("file", "symlink"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "demo"
                journal = root / "install-state.json"
                foreign = Path(tmp) / "foreign"
                foreign.write_text("external-data")
                def preflight(*args):
                    root.mkdir()
                def storage(*args):
                    journal.rename(root / "original-journal")
                    if kind == "file":
                        journal.write_text("external-data")
                    else:
                        journal.symlink_to(foreign)
                with patch.object(democtl, "preflight_all", side_effect=preflight), \
                     patch.object(democtl, "status", return_value={"containers": []}), \
                     patch.object(democtl, "storage_lifecycle", side_effect=storage), \
                     patch.object(democtl, "start_prepared_novashop") as nova:
                    with self.assertRaisesRegex(ValueError, "Demo install journal identity changed"):
                        democtl.install_all("storage", "key", "nova", root,
                                            "source", "producer", "sha",
                                            enterprise_contract="contract.json")
                    nova.assert_not_called()
                self.assertEqual(journal.read_text(), "external-data")
                self.assertEqual(foreign.read_text(), "external-data")

    def test_install_all_refuses_existing_or_symlink_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "contract.json"
            valid = {"product": "AIOps Enterprise", "contract_major": 1,
                     "capabilities": {"synthetic_ingest": 1, "evidence_read": 1}}
            doc.write_text(json.dumps(valid))
            root = Path(tmp) / "demo"
            root.mkdir()
            journal = root / "install-state.json"
            journal.write_text('{"state":"partial-failure-inspect-before-retry"}')
            with patch.object(democtl, "preflight_all") as preflight, \
                 patch.object(democtl, "storage_lifecycle") as storage:
                with self.assertRaisesRegex(ValueError, "Existing Demo install journal"):
                    democtl.install_all("storage", "key", "nova", root,
                                        "source", "producer", "sha",
                                        enterprise_contract=doc)
                preflight.assert_not_called()
                storage.assert_not_called()
            self.assertIn("partial-failure", journal.read_text())
            journal.unlink()
            journal.symlink_to(Path(tmp) / "absent")
            with patch.object(democtl, "preflight_all") as preflight:
                with self.assertRaisesRegex(ValueError, "Existing Demo install journal"):
                    democtl.install_all("storage", "key", "nova", root,
                                        "source", "producer", "sha",
                                        enterprise_contract=doc)
                preflight.assert_not_called()

    def test_enterprise_document_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "contract.json"
            valid = {"product": "AIOps Enterprise", "contract_major": 1,
                     "capabilities": {"synthetic_ingest": 1, "evidence_read": 1}}
            doc.write_text(json.dumps(valid))
            result = democtl.check_enterprise_contract(doc)
            self.assertTrue(result["compatible"])
            self.assertFalse(result["connected"])
            for bad in ({}, {**valid, "contract_major": 2},
                        {**valid, "capabilities": {}}):
                doc.write_text(json.dumps(bad))
                with patch.object(democtl, "preflight_all") as preflight:
                    with self.assertRaises(ValueError):
                        democtl.install_all("storage", "key", "nova", "new",
                                            "source", "producer", "sha",
                                            enterprise_contract=doc)
                    preflight.assert_not_called()

    def test_unknown_module_rejected_before_docker(self):
        runner = Mock()
        with self.assertRaises(KeyError):
            democtl.status("enterprise", runner)
        runner.assert_not_called()


if __name__ == "__main__":
    unittest.main()
