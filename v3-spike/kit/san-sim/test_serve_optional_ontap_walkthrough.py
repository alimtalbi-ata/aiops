"""Focused unit and real-loopback HTTP tests for optional ONTAP delivery."""
from contextlib import contextmanager
from pathlib import Path
import json
import subprocess
import sys
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from serve_optional_ontap_walkthrough import Handler, HOST


@contextmanager
def local_server():
    server = ThreadingHTTPServer((HOST, 0), Handler)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield f"http://{HOST}:{server.server_port}"
    finally:
        server.shutdown()
        worker.join(timeout=3)
        server.server_close()


def fetch(url, method="GET"):
    try:
        with urlopen(Request(url, method=method), timeout=3) as response:
            return response.status, response.headers, response.read()
    except HTTPError as exc:
        return exc.code, exc.headers, exc.read()


class DeliveryTests(unittest.TestCase):
    def test_loopback_only(self):
        self.assertEqual(HOST, "127.0.0.1")

    def test_real_http_only_explicit_routes(self):
        with local_server() as base:
            status, headers, body = fetch(base + "/")
            self.assertEqual(status, 200)
            self.assertIn(b"Chronologie des preuves ONTAP", body)
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertEqual(headers["X-Frame-Options"], "DENY")
            self.assertEqual(fetch(base + "/observed_source_timeline.html")[0], 200)
            status, _, body = fetch(base + "/healthz")
            self.assertEqual(status, 200)
            self.assertIn(b"OPTIONAL_DEMO_ONLY", body)
            for path in ("/ui_synthetic_ontap_operator_bundle.json", "/.env",
                         "/../../etc/passwd", "/observed_source_timeline.html?token=abc"):
                with self.subTest(path=path):
                    self.assertEqual(fetch(base + path)[0], 404)

    def test_local_panel_only_exposes_model_and_display(self):
        with local_server() as base:
            self.assertIn(b'href="/ontap"', fetch(base + "/launch")[2])
            for url, name in (("/ontap", "ontap-play.html"),
                              ("/gamma_observed_e17.js", "gamma_observed_e17.js")):
                status, _, body = fetch(base + url)
                self.assertEqual(status, 200)
                self.assertEqual(body, (Path(__file__).parent / name).read_bytes())
                self.assertEqual(fetch(base + url + "?run=x")[0], 404)
                self.assertEqual(fetch(base + url, method="POST")[0], 405)
            for url in ("/gamma_observed_e17.py", "/observed_e17_play_store.py", "/api/e17"):
                self.assertEqual(fetch(base + url)[0], 404)

    def test_storage_launcher_serves_exact_model_assets_only(self):
        root = Path(__file__).parent
        with local_server() as base:
            self.assertIn(b'href="/storage"', fetch(base + "/launch")[2])
            status, headers, body = fetch(base + "/storage")
            self.assertEqual(status, 200)
            self.assertEqual(body, (root / "gamma-storage-catalog.html").read_bytes())
            self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
            view = json.loads(fetch(base + "/gamma-storage-view.json")[2])
            self.assertEqual(len(view["scenarios"]), 42)
            self.assertTrue(view["read_only"])
            self.assertFalse(view["connected_to_enterprise"])
            for module in ("storage-playback.mjs", "array-model.mjs", "nas-model.mjs"):
                status, headers, body = fetch(base + "/" + module)
                self.assertEqual(status, 200)
                self.assertEqual(headers.get_content_type(), "text/javascript")
                self.assertEqual(body, (root / module).read_bytes())
            for path in ("/storage?tenant=x", "/storage/", "/storage-playback.mjs?x=1",
                         "/multivendor_catalog.py", "/observed-private.json", "/test.mjs"):
                self.assertEqual(fetch(base + path)[0], 404)
            self.assertEqual(fetch(base + "/storage", method="POST")[0], 405)

    def test_launcher_is_explicitly_synthetic_and_optional(self):
        with patch("serve_optional_ontap_walkthrough.COCKPIT_URL", None):
            with local_server() as base:
                status, _, body = fetch(base + "/launch")
                self.assertEqual(status, 200)
                self.assertIn(b"Extension Demo ONTAP", body)
                self.assertIn(b"chronologie ONTAP", body)
                self.assertIn(b"non configur", body)
                self.assertNotIn(b'href="https://', body)

    def test_launcher_links_configured_https_cockpit_only(self):
        with patch("serve_optional_ontap_walkthrough.COCKPIT_URL", "https://gamma.example.org"):
            with local_server() as base:
                status, _, body = fetch(base + "/launch")
                self.assertEqual(status, 200)
                self.assertIn(b'href="https://gamma.example.org"', body)
                self.assertIn(b'rel="noopener noreferrer"', body)

    def test_cli_rejects_non_https_or_credential_bearing_cockpit(self):
        script = Path(__file__).with_name("serve_optional_ontap_walkthrough.py")
        for value in ("http://127.0.0.1:18080", "https://user:pass@gamma.example.org",
                      "https://gamma.example.org/path", "https://gamma.example.org/?token=x",
                      "https://gamma.example.org/#secret", "javascript:alert(1)"):
            with self.subTest(value=value):
                result = subprocess.run(
                    [sys.executable, str(script), "--port", "18773",
                     "--cockpit-url", value], capture_output=True, text=True, timeout=5)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("must be an HTTPS origin", result.stderr)

    def test_cli_rejects_invalid_port_before_binding(self):
        script = Path(__file__).with_name("serve_optional_ontap_walkthrough.py")
        result = subprocess.run([sys.executable, str(script), "--port", "80"],
                                capture_output=True, text=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("port must be 1024..65535", result.stderr)

    def test_real_http_rejects_writes(self):
        with local_server() as base:
            self.assertEqual(fetch(base + "/", method="POST")[0], 405)
            self.assertEqual(fetch(base + "/", method="HEAD")[0], 405)


if __name__ == "__main__":
    unittest.main()
