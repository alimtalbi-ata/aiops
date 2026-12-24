import hashlib
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from demo_evidence_http import LoopbackFixtureTransport
from demo_evidence_exchange import exchange


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, item):
        raw = json.dumps(item).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        if self.path != "/api/evidence":
            return self.reply(404, {})
        item = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        digest = hashlib.sha256(json.dumps(item["payload"], sort_keys=True,
                                          separators=(",", ":")).encode()).hexdigest()
        identity = hashlib.sha256((item["source"] + ":" + digest).encode()).hexdigest()
        receipt = {"evidence_id": "EVD-" + identity[:24], "payload_hash": digest}
        self.server.items[receipt["evidence_id"]] = {**item, **receipt}
        self.reply(201, receipt)

    def do_GET(self):
        item = self.server.items.get(self.path.removeprefix("/api/evidence/"))
        self.reply(200 if item else 404, item or {})


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.items = {}
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join, 5)
        self.addCleanup(self.server.shutdown)
        self.transport = LoopbackFixtureTransport(self.server.server_port)

    def test_roundtrip_both_modules(self):
        for module in ("storage", "novashop"):
            result = exchange(self.transport, module, "RUN-0123456789ABCDEF",
                              "latency_ms", 40, "incident")
            self.assertTrue(result["readback_matches"])
            self.assertFalse(result["production_authorized"])
        self.assertEqual(len(self.server.items), 2)

    def test_missing_evidence(self):
        with self.assertRaisesRegex(ValueError, "404"):
            self.transport.read("EVD-missing")

    def test_reject_non_synthetic(self):
        with self.assertRaises(ValueError):
            self.transport.submit({"provenance": {"synthetic": False}})
        self.assertFalse(self.server.items)
