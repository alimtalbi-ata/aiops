"""Only the GLPI loopback probe is exercised; no Docker or installed modules."""
import contextlib
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from glpi_http_probe import probe_glpi_http


@contextlib.contextmanager
def local_server(code):
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append((self.path, self.headers.get("Authorization")))
            self.send_response(code)
            self.send_header("Location", "/must-not-follow")
            self.end_headers()

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server.server_port, calls
        finally:
            server.shutdown()
            thread.join()


class ProbeContract(unittest.TestCase):
    def test_root_response_and_redirect_without_following(self):
        for code in (200, 302):
            with self.subTest(code=code), local_server(code) as (port, calls):
                self.assertEqual(probe_glpi_http(port), {
                    "status": code, "state": "HTTP_RESPONDING", "http_verified": True,
                })
                self.assertEqual(calls, [("/", None)])

    def test_bad_status_stays_unverified(self):
        with local_server(503) as (port, calls):
            self.assertEqual(probe_glpi_http(port), {
                "status": 503, "state": "HTTP_UNEXPECTED_STATUS", "http_verified": False,
            })
            self.assertEqual(calls, [("/", None)])

    def test_transport_failure_redacts_details(self):
        with patch("glpi_http_probe.HTTPConnection") as factory:
            factory.return_value.request.side_effect = TimeoutError("not-for-output")
            self.assertEqual(probe_glpi_http(18081), {
                "status": None, "state": "HTTP_UNAVAILABLE", "http_verified": False,
            })
            factory.assert_called_once_with("127.0.0.1", 18081, timeout=3)
            factory.return_value.close.assert_called_once()

    def test_refuses_foreign_or_invalid_port_before_any_request(self):
        for port in (True, 80, 18080, 65536, "18081"):
            with self.subTest(port=port), patch("glpi_http_probe.HTTPConnection") as factory:
                with self.assertRaises(ValueError):
                    probe_glpi_http(port)
                factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
