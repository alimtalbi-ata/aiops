import base64
import hashlib
import json
import threading
import unittest

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

from evidence_context_adapter import retrieve_verified_evidence
from bounded_http_transport import get_e36_evidence_page

RID = "RUN-" + "A" * 16
EID = "EVD-" + "B" * 16
TOKEN = "T" * 48

PAYLOAD = {"message": "GAMMA evidence é " * 2000}

RAW = json.dumps(
    PAYLOAD, sort_keys=True, separators=(",", ":")
).encode()

DIGEST = hashlib.sha256(RAW).hexdigest()


class E36ContextTests(unittest.TestCase):

    def setUp(self):
        self.calls = []
        self.mutation = None
        owner = self

        class Handler(BaseHTTPRequestHandler):

            def log_message(self, *args):
                pass

            def do_GET(self):
                owner.calls.append(self.path)

                url = urlsplit(self.path)

                if (
                    self.headers.get("Authorization")
                    != "Bearer " + TOKEN
                    or url.path
                    != f"/internal/evidence/e36/{RID}/{EID}"
                ):
                    self.send_error(401)
                    return

                params = parse_qs(url.query)
                offset = int(params["offset"][0])
                limit = int(params["limit"][0])

                chunk = RAW[offset:offset + limit]
                end = offset + len(chunk)

                page = {
                    "classification": "SYNTHETIC_E36_READBACK",
                    "run_id": RID,
                    "evidence_id": EID,
                    "payload_hash": DIGEST,
                    "total_bytes": len(RAW),
                    "offset": offset,
                    "next_offset": end if end < len(RAW) else None,
                    "chunk_base64": base64.b64encode(chunk).decode(),
                    "complete": end == len(RAW),
                    "operational_decision": "DENY",
                    "production_authorized": False
                }

                if owner.mutation:
                    owner.mutation(page)

                body = json.dumps(page).encode()

                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), Handler
        )

        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.01},
            daemon=True
        )
        self.thread.start()

        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)

        self.port = self.server.server_port

    def retrieve(self, **kwargs):
        return retrieve_verified_evidence(
            self.port, TOKEN, RID, EID, DIGEST, **kwargs
        )

    def test_verified_reconstruction(self):
        result = self.retrieve()
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(result["payload"], PAYLOAD)
        self.assertTrue(result["integrity_verified"])
        self.assertGreater(len(self.calls), 1)
        self.assertEqual(result["operational_decision"], "DENY")
        self.assertIs(result["production_authorized"], False)

    def test_budget_exceeded(self):
        result = self.retrieve(byte_budget=1024)
        self.assertEqual(result["status"], "BUDGET_EXCEEDED")
        self.assertIsNone(result["payload"])
        self.assertFalse(result["integrity_verified"])
        self.assertEqual(len(self.calls), 1)

    def test_exact_budget(self):
        result = self.retrieve(byte_budget=len(RAW))
        self.assertEqual(result["payload"], PAYLOAD)

    def test_wrong_run(self):
        self.mutation = lambda p: p.update(
            run_id="RUN-" + "C"*16
        )
        with self.assertRaises(ValueError):
            self.retrieve()
        self.assertGreater(len(self.calls), 0)

    def test_wrong_evidence(self):
        self.mutation = lambda p: p.update(
            evidence_id="EVD-" + "C"*16
        )
        with self.assertRaises(ValueError):
            self.retrieve()
        self.assertGreater(len(self.calls), 0)

    def test_wrong_hash(self):
        self.mutation = lambda p: p.update(
            payload_hash="0"*64
        )
        with self.assertRaises(ValueError):
            self.retrieve()
        self.assertGreater(len(self.calls), 0)

    def test_corrupted_chunk(self):
        def corrupt(page):
            chunk = base64.b64decode(page["chunk_base64"])
            chunk = b"X" + chunk[1:]
            page["chunk_base64"] = base64.b64encode(chunk).decode()

        self.mutation = corrupt
        with self.assertRaises(ValueError):
            self.retrieve()
        self.assertGreater(len(self.calls), 0)

    def test_invalid_base64(self):
        self.mutation = lambda p: p.update(chunk_base64="!!!")
        with self.assertRaises(ValueError):
            self.retrieve()
        self.assertGreater(len(self.calls), 0)

    def test_invalid_pagination(self):
        self.mutation = lambda p: p.update(next_offset=0)
        with self.assertRaises(ValueError):
            self.retrieve()
        self.assertGreater(len(self.calls), 0)

    def test_premature_completion(self):
        self.mutation = lambda p: p.update(
            complete=True, next_offset=None
        )
        with self.assertRaises(ValueError):
            self.retrieve()
        self.assertGreater(len(self.calls), 0)

    def test_production_authority_refused(self):
        self.mutation = lambda p: p.update(
            production_authorized=True
        )
        with self.assertRaises(ValueError):
            self.retrieve()
        self.assertGreater(len(self.calls), 0)

    def test_operational_authority_refused(self):
        self.mutation = lambda p: p.update(
            operational_decision="ALLOW"
        )
        with self.assertRaises(ValueError):
            self.retrieve()
        self.assertGreater(len(self.calls), 0)

    def test_invalid_transport_scope(self):
        with self.assertRaises(ValueError):
            get_e36_evidence_page(
                self.port, TOKEN, "INVALID", EID
            )
        self.assertEqual(self.calls, [])

    def test_invalid_transport_token(self):
        with self.assertRaises(ValueError):
            get_e36_evidence_page(
                self.port, "invalid", RID, EID
            )
        self.assertEqual(self.calls, [])

    def test_invalid_transport_bounds(self):
        for offset, size in [
            (-1, 100), (0, 0), (0, 16385)
        ]:
            with self.subTest(offset=offset, size=size):
                with self.assertRaises(ValueError):
                    get_e36_evidence_page(
                        self.port, TOKEN, RID, EID,
                        offset=offset, page_size=size
                    )
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
