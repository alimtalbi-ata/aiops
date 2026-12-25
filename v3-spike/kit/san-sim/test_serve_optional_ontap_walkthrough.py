"""Focused unit and real-loopback HTTP tests for optional ONTAP delivery."""
from contextlib import contextmanager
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

    def test_real_http_rejects_writes(self):
        with local_server() as base:
            self.assertEqual(fetch(base + "/", method="POST")[0], 405)
            self.assertEqual(fetch(base + "/", method="HEAD")[0], 405)


if __name__ == "__main__":
    unittest.main()
