import os
import json
import unittest
import base64
import hashlib

from threading import Thread
from http.client import HTTPConnection
from http.server import (
    BaseHTTPRequestHandler,
    ThreadingHTTPServer
)
from urllib.parse import urlsplit, parse_qs
from unittest.mock import patch

from test_e36_gateway import E36GatewayTests
from evidence_context_adapter import retrieve_verified_evidence


TOKEN = "a" * 64
RID = "RUN-" + "A" * 16
EID = "EVD-" + "B" * 16

PAYLOAD = {"message": "synthetic E36 evidence " * 1200}

RAW = json.dumps(
    PAYLOAD,
    sort_keys=True,
    separators=(",", ":")
).encode()

SHA = hashlib.sha256(RAW).hexdigest()

PATH = (
    f"/internal/evidence/e36/{RID}/{EID}"
    "?offset=0&limit=16384"
)


class Upstream(BaseHTTPRequestHandler):

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.calls.append({
            "path": self.path,
            "authorization": self.headers.get(
                "Authorization"
            )
        })

        status = self.server.response_status

        if self.headers.get("Authorization") != \
                "Bearer " + TOKEN:
            status = 401

        if status != 200:
            raw = b'{"error":"synthetic"}'
        else:
            query = parse_qs(
                urlsplit(self.path).query
            )

            offset = int(query["offset"][0])
            limit = int(query["limit"][0])

            chunk = RAW[offset:offset + limit]
            end = offset + len(chunk)
            complete = end == len(RAW)

            raw = json.dumps({
                "classification": "SYNTHETIC_E36_READBACK",
                "run_id": RID,
                "evidence_id": EID,
                "payload_hash": SHA,
                "total_bytes": len(RAW),
                "offset": offset,
                "next_offset": None if complete else end,
                "chunk_base64": base64.b64encode(
                    chunk
                ).decode(),
                "complete": complete,
                "operational_decision": "DENY",
                "production_authorized": False
            }).encode()

        if self.server.oversized:
            raw = b"x" * 65537

        self.send_response(status)
        self.send_header(
            "Content-Type", "application/json"
        )
        self.send_header(
            "Content-Length", str(len(raw))
        )
        self.end_headers()
        self.wfile.write(raw)


class E36GatewayHTTPTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        E36GatewayTests.setUpClass()
        cls.gateway = E36GatewayTests.gateway

    def start_server(self, handler):
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0), handler
        )

        thread = Thread(
            target=server.serve_forever,
            daemon=True
        )
        thread.start()

        def cleanup():
            server.shutdown()
            server.server_close()
            thread.join(5)

        self.addCleanup(cleanup)
        return server

    def setUp(self):
        self.env = {
            "AIOPS_V3_GAMMA_CONTAINER_LAB": "1",
            "AIOPS_V3_GAMMA_E36_LAB": "1",
            "AIOPS_V3_E36_EVIDENCE_READBACK": "1"
        }

        env_patch = patch.dict(
            os.environ, self.env, clear=True
        )
        env_patch.start()
        self.addCleanup(env_patch.stop)

        self.upstream = self.start_server(Upstream)
        self.upstream.calls = []
        self.upstream.response_status = 200
        self.upstream.oversized = False

        self.relay = self.start_server(
            self.gateway.Relay
        )
        self.relay.history_only = False

        # Test-only substitution of the upstream destination.
        ports = {
            self.relay.server_port: (
                "evidence",
                self.upstream.server_port,
                {"GET": r"/api/evidence\?run_id=.*"}
            )
        }

        port_patch = patch.object(
            self.gateway, "PORTS", ports
        )
        port_patch.start()
        self.addCleanup(port_patch.stop)

        real_connection = HTTPConnection

        def local_connection(host, port, **kwargs):
            if host != "evidence":
                raise AssertionError("unexpected upstream")
            return real_connection(
                "127.0.0.1", port, **kwargs
            )

        connection_patch = patch.object(
            self.gateway,
            "HTTPConnection",
            side_effect=local_connection
        )
        connection_patch.start()
        self.addCleanup(connection_patch.stop)

    def request(self, path=PATH, token=TOKEN, method="GET"):
        conn = HTTPConnection(
            "127.0.0.1",
            self.relay.server_port,
            timeout=10
        )

        headers = {}

        if token is not None:
            headers["Authorization"] = "Bearer " + token

        try:
            conn.request(method, path, headers=headers)
            response = conn.getresponse()

            return (
                response.status,
                dict(response.getheaders()),
                response.read()
            )
        finally:
            conn.close()

    def test_authenticated_readback(self):
        status, headers, raw = self.request()

        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(len(self.upstream.calls), 1)
        self.assertEqual(
            self.upstream.calls[0]["authorization"],
            "Bearer " + TOKEN
        )

        self.assertEqual(
            json.loads(raw)["payload_hash"], SHA
        )

    def test_paginated_end_to_end(self):
        result = retrieve_verified_evidence(
            self.relay.server_port,
            TOKEN,
            RID,
            EID,
            SHA,
            byte_budget=32768
        )

        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(result["payload"], PAYLOAD)
        self.assertTrue(result["integrity_verified"])
        self.assertEqual(len(self.upstream.calls), 2)

    def test_missing_token_stops_upstream(self):
        status, _, _ = self.request(token=None)
        self.assertEqual(status, 503)
        self.assertEqual(self.upstream.calls, [])

    def test_wrong_token_stops_upstream(self):
        status, _, _ = self.request(token="b" * 64)
        self.assertEqual(status, 503)
        self.assertEqual(self.upstream.calls, [])

    def test_disabled_stops_upstream(self):
        os.environ["AIOPS_V3_GAMMA_E36_LAB"] = "0"

        status, _, _ = self.request()
        self.assertEqual(status, 503)
        self.assertEqual(self.upstream.calls, [])

    def test_historical_profile_stops_upstream(self):
        self.relay.history_only = True

        status, _, _ = self.request()
        self.assertEqual(status, 503)
        self.assertEqual(self.upstream.calls, [])

    def test_invalid_query_stops_upstream(self):
        status, _, _ = self.request(
            path=PATH + "&extra=1"
        )
        self.assertEqual(status, 503)
        self.assertEqual(self.upstream.calls, [])

    def test_post_stops_upstream(self):
        status, _, _ = self.request(method="POST")
        self.assertEqual(status, 503)
        self.assertEqual(self.upstream.calls, [])

    def test_redirect_refused(self):
        self.upstream.response_status = 302

        status, _, _ = self.request()
        self.assertEqual(status, 503)
        self.assertEqual(len(self.upstream.calls), 1)

    def test_oversized_response_refused(self):
        self.upstream.oversized = True

        status, _, _ = self.request()
        self.assertEqual(status, 503)

    def test_upstream_error_preserved(self):
        self.upstream.response_status = 404

        status, _, _ = self.request()
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
