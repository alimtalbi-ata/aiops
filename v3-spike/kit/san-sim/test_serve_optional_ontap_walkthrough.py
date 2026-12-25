"""Focused negative tests for optional ONTAP static HTTP delivery."""
import io
import unittest
from unittest.mock import patch

from serve_optional_ontap_walkthrough import Handler, HOST


class FakeConnection:
    def makefile(self, mode, buffering=None):
        return io.BytesIO(b"") if "r" in mode else self.output

    def __init__(self):
        self.output = io.BytesIO()

    def sendall(self, data):
        self.output.write(data)

    def close(self):
        pass


class DeliveryTests(unittest.TestCase):
    def invoke(self, method, path):
        conn = FakeConnection()
        request = f"{method} {path} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode()
        with patch.object(Handler, "log_message", lambda *args: None):
            Handler(request, ("127.0.0.1", 1), None) if False else None
        # Dispatch directly using a socket-free instance to assert response headers.
        handler = object.__new__(Handler)
        handler.request_version = "HTTP/1.1"
        handler.command = method
        handler.path = path
        handler.wfile = conn.output
        handler.send_response = lambda status: conn.output.write(f"HTTP {status}\r\n".encode())
        handler.send_header = lambda key, value: conn.output.write(f"{key}: {value}\r\n".encode())
        handler.end_headers = lambda: conn.output.write(b"\r\n")
        getattr(handler, "do_" + method)()
        return conn.output.getvalue()

    def test_loopback_only(self):
        self.assertEqual(HOST, "127.0.0.1")

    def test_only_explicit_static_routes(self):
        self.assertIn(b"HTTP 200", self.invoke("GET", "/"))
        self.assertIn(b"HTTP 200", self.invoke("GET", "/observed_source_timeline.html"))
        self.assertIn(b"OPTIONAL_DEMO_ONLY", self.invoke("GET", "/healthz"))
        for path in ("/ui_synthetic_ontap_operator_bundle.json", "/.env",
                     "/../../etc/passwd", "/observed_source_timeline.html?token=abc"):
            with self.subTest(path=path):
                self.assertIn(b"HTTP 404", self.invoke("GET", path))

    def test_writes_denied(self):
        self.assertIn(b"HTTP 405", self.invoke("POST", "/"))
        self.assertIn(b"Cache-Control: no-store", self.invoke("GET", "/"))


if __name__ == "__main__":
    unittest.main()
