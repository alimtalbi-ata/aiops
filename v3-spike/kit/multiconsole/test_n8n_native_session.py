"""Offline contract of the disposable n8n capture session, not a live n8n test."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("capture", Path(__file__).with_name("n8n-capture.py"))
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)


class NativeCaptureSessionTest(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.secret = Path(d.name) / "owner-secret"
        self.origin = "http://127.0.0.1:18098"
        self.password = "V3Lab!" + "b" * 48
        capture.save_private_password(self.secret, self.password)
        self.request = Mock()
        self.request.post.return_value = Mock(ok=True, status=200)

    def test_normal_login_once_then_erase(self):
        self.assertEqual(self.secret.stat().st_mode & 0o777, 0o600)
        capture.fresh_capture_session(self.request, self.origin, self.secret)
        self.request.post.assert_called_once_with(self.origin + "/rest/login",
            data={"emailOrLdapLoginId": capture.OWNER_EMAIL, "password": self.password},
            timeout=30000, max_redirects=0)
        self.assertFalse(self.secret.exists())

    def test_401_stops_without_retry_or_leak(self):
        self.request.post.return_value = Mock(ok=False, status=401)
        with self.assertRaisesRegex(RuntimeError, "^native owner login HTTP 401$"):
            capture.fresh_capture_session(self.request, self.origin, self.secret)
        self.request.post.assert_called_once()
        self.assertFalse(self.secret.exists())

    def test_transport_error_is_redacted_and_erases(self):
        self.request.post.side_effect = capture.PlaywrightError("sensitive test string")
        with self.assertRaisesRegex(RuntimeError, "^native owner login transport failure$") as err:
            capture.fresh_capture_session(self.request, self.origin, self.secret)
        self.assertTrue(err.exception.__suppress_context__)
        self.assertFalse(self.secret.exists())

    def test_permissive_mode_rejected_before_login(self):
        self.secret.chmod(0o644)
        with self.assertRaisesRegex(RuntimeError, "^private owner credential required$"):
            capture.fresh_capture_session(self.request, self.origin, self.secret)
        self.request.post.assert_not_called()

    def test_symlink_rejected_before_login(self):
        other = self.secret.with_name("other")
        self.secret.rename(other)
        self.secret.symlink_to(other)
        with self.assertRaisesRegex(RuntimeError, "^private owner credential required$"):
            capture.fresh_capture_session(self.request, self.origin, self.secret)
        self.request.post.assert_not_called()

    def test_cli_setup_sends_native_request_then_preserves_only_private_secret(self):
        self.secret.unlink()
        ctx = Mock()
        browser = Mock()
        browser.new_context.return_value = ctx
        ctx.request.get.return_value = Mock(ok=True, status=200)
        ctx.request.post.return_value = Mock(ok=True, status=200)
        native = Mock()
        native.chromium.launch.return_value = browser
        fake = Mock()
        fake.__enter__ = Mock(return_value=native)
        fake.__exit__ = Mock(return_value=False)
        root = self.secret.parent
        private = root / "n8n-private"
        private.mkdir(mode=0o700)
        with patch.object(capture, "sync_playwright", return_value=fake), patch.object(
            capture.secrets, "token_hex", return_value="b" * 48
        ), patch.object(capture.sys, "argv", ["n8n-capture.py", "setup"]), patch.dict(
            capture.os.environ,
            {"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted","RUNNER_TEMP":str(root),
             "V3_N8N_UI_PORT":"18098"},
        ):
            capture.main()
        ctx.request.post.assert_called_once_with(self.origin + "/rest/owner/setup",
            data={"email": capture.OWNER_EMAIL, "firstName": "AIOPS", "lastName": "LAB",
                  "password": self.password}, timeout=30000, max_redirects=0)
        ctx.storage_state.assert_not_called()
        private_file, = private.iterdir()
        self.assertEqual(private_file.stat().st_mode & 0o777, 0o600)
        browser.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
