"""Focused offline contract tests; no Enterprise deployment or network calls."""
import base64
import hashlib
import io
import json
import unittest
from urllib.error import HTTPError

from observed_enterprise_http_adapter import EnterpriseObservedHTTPAdapter, _RejectRedirects

TENANT = "demo-ci"
RUN = "RUN-ABCDEF0123456789"
RAW = b'{"phase":"DEGRADED","synthetic":true}'
DIGEST = hashlib.sha256(RAW).hexdigest()
AUTH = {"tenant_id": TENANT, "core_run_id": RUN, "authorized": True}
DRAFT = {"external_id": "sim:1:2", "payload": {
    "input_sha256": DIGEST,
    "source_packet_base64": base64.b64encode(RAW).decode()}}


class Response:
    status = 200
    def __init__(self, value):
        self.body = io.BytesIO(json.dumps(value).encode())
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, n):
        return self.body.read(n)


class AdapterTests(unittest.TestCase):
    def make(self, transport):
        return EnterpriseObservedHTTPAdapter(
            base_url="https://enterprise.example.test",
            bearer_token="signed-token", authorization=AUTH, transport=transport)

    def test_post_once_and_ack_contract(self):
        requests = []
        def transport(req, timeout):
            requests.append((req, timeout))
            return Response({"evidence_id": "EVD-1", "inserted": True})
        adapter = self.make(transport)
        ack = adapter.submit(TENANT, RUN, "a" * 64, DRAFT)
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0][0].get_method(), "POST")
        self.assertEqual(requests[0][1], 5)
        body = json.loads(requests[0][0].data)
        self.assertEqual(body["source_sha256"], DIGEST)
        self.assertEqual(body["run_id"], RUN)
        self.assertEqual(ack["core_run_id"], RUN)
        self.assertEqual(ack["external_id"], DRAFT["external_id"])

    def test_rejects_bad_ack_without_retry(self):
        attempts = []
        def transport(req, timeout):
            attempts.append(req)
            return Response({"evidence_id": "EVD-1", "inserted": "true"})
        with self.assertRaisesRegex(ValueError, "unverified"):
            self.make(transport).submit(TENANT, RUN, "a" * 64, DRAFT)
        self.assertEqual(len(attempts), 1)

    def test_rejects_non_string_evidence_ack_without_retry(self):
        requests = []
        def transport(req, timeout):
            requests.append(req)
            return Response({"evidence_id": 123, "inserted": True})
        with self.assertRaisesRegex(ValueError, "unverified"):
            self.make(transport).submit(TENANT, RUN, "a" * 64, DRAFT)
        self.assertEqual(len(requests), 1)

    def test_http_conflict_no_retry(self):
        attempts = []
        def transport(req, timeout):
            attempts.append(req)
            raise HTTPError(req.full_url, 409, "Conflict", {}, None)
        with self.assertRaises(HTTPError):
            self.make(transport).submit(TENANT, RUN, "a" * 64, DRAFT)
        self.assertEqual(len(attempts), 1)

    def test_scope_and_digest_fail_before_io(self):
        attempts = []
        def transport(req, timeout):
            attempts.append(req)
            raise AssertionError("must not send")
        adapter = self.make(transport)
        with self.assertRaises(ValueError):
            adapter.submit("foreign", RUN, "a" * 64, DRAFT)
        with self.assertRaisesRegex(ValueError, "digest"):
            adapter.submit(TENANT, RUN, "a" * 64, {
                **DRAFT, "payload": {**DRAFT["payload"], "input_sha256": "0" * 64}})
        self.assertEqual(attempts, [])

    def test_acknowledgement_readback_matches_evidence_without_repost(self):
        calls = []
        def transport(req, timeout):
            calls.append(req.get_method())
            return Response({"tenant_id": TENANT, "run_id": RUN,
                             "external_id": DRAFT["external_id"],
                             "source_sha256": DIGEST,
                             "source_base64": DRAFT["payload"]["source_packet_base64"],
                             "evidence_id": "EVD-1"})
        receipt = {"tenant_id": TENANT, "core_run_id": RUN,
                   "external_id": DRAFT["external_id"],
                   "source_sha256": DIGEST, "evidence_id": "EVD-1"}
        result = self.make(transport).verify_acknowledged_source(receipt)
        self.assertTrue(result["source_readback_verified"])
        self.assertFalse(result["source_to_core_provenance_verified"])
        self.assertFalse(result["tenant_acl_qualified"])
        self.assertEqual(calls, ["GET"])
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.make(transport).verify_acknowledged_source(
                {**receipt, "evidence_id": "EVD-OTHER"})
        self.assertEqual(calls, ["GET", "GET"])
        with self.assertRaisesRegex(ValueError, "untrusted"):
            self.make(transport).verify_acknowledged_source(
                {**receipt, "tenant_id": "foreign"})
        self.assertEqual(calls, ["GET", "GET"])

    def test_oversized_acknowledged_evidence_rejected_without_get(self):
        requests = []
        def transport(req, timeout):
            requests.append(req)
            raise AssertionError("untrusted acknowledgement must not reach network")
        receipt = {"tenant_id": TENANT, "core_run_id": RUN,
                   "external_id": DRAFT["external_id"],
                   "source_sha256": DIGEST, "evidence_id": "E" * 257}
        with self.assertRaisesRegex(ValueError, "untrusted"):
            self.make(transport).verify_acknowledged_source(receipt)
        self.assertEqual(requests, [])

    def test_three_phase_source_readback_and_duplicate_rejection(self):
        phases = ("BASELINE", "DEGRADED", "RESTORED")
        packets = {phase: json.dumps({"phase": phase, "synthetic": True}).encode()
                   for phase in phases}
        digests = {phase: hashlib.sha256(raw).hexdigest()
                   for phase, raw in packets.items()}
        receipts = [{"phase": phase, "tenant_id": TENANT, "core_run_id": RUN,
                     "external_id": "sim:" + phase, "source_sha256": digests[phase],
                     "evidence_id": "EVD-" + phase} for phase in phases]
        requests = []
        def transport(req, timeout):
            requests.append(req.get_method())
            external = req.full_url.rsplit("/", 1)[-1]
            from urllib.parse import unquote
            external = unquote(external)
            return Response({"tenant_id": TENANT, "run_id": RUN,
                             "external_id": external,
                             "source_sha256": digests[external.split(":")[-1]],
                             "source_base64": base64.b64encode(
                                 packets[external.split(":")[-1]]).decode(),
                             "evidence_id": "EVD-" + external.split(":")[-1]})
        adapter = self.make(transport)
        result = adapter.verify_three_phase_sources(receipts)
        self.assertEqual([x["phase"] for x in result["phases"]], list(phases))
        self.assertEqual(requests, ["GET", "GET", "GET"])
        self.assertFalse(result["core_admitted"])
        self.assertFalse(result["tenant_acl_qualified"])
        with self.assertRaisesRegex(ValueError, "duplicate or unordered"):
            adapter.verify_three_phase_sources([receipts[0], receipts[0], receipts[2]])
        self.assertEqual(len(requests), 3)
        with self.assertRaisesRegex(ValueError, "duplicate or unordered"):
            adapter.verify_three_phase_sources([receipts[0], receipts[1],
                {**receipts[2], "tenant_id": "foreign"}])
        with self.assertRaisesRegex(ValueError, "duplicate or unordered"):
            adapter.verify_three_phase_sources([receipts[0], receipts[1],
                {**receipts[2], "source_sha256": "bad"}])
        with self.assertRaisesRegex(ValueError, "duplicate or unordered"):
            adapter.verify_three_phase_sources([receipts[0], receipts[1],
                {**receipts[2], "source_sha256": receipts[0]["source_sha256"]}])
        self.assertEqual(len(requests), 3)

    def test_get_packet_does_not_forge_provenance(self):
        def transport(req, timeout):
            self.assertEqual(req.get_method(), "GET")
            return Response({"tenant_id": TENANT, "run_id": RUN,
                             "external_id": DRAFT["external_id"],
                             "source_sha256": DIGEST,
                             "source_base64": DRAFT["payload"]["source_packet_base64"]})
        with self.assertRaisesRegex(ValueError, "lacks Demo draft provenance"):
            self.make(transport).read(TENANT, RUN, DRAFT["external_id"])

    def test_source_only_readback_is_independently_verified(self):
        def transport(req, timeout):
            return Response({"tenant_id": TENANT, "run_id": RUN,
                             "external_id": DRAFT["external_id"],
                             "source_sha256": DIGEST,
                             "source_base64": DRAFT["payload"]["source_packet_base64"],
                             "evidence_id": "EVD-1"})
        result = self.make(transport).read_source(TENANT, RUN, DRAFT["external_id"])
        self.assertEqual(result["source_bytes"], RAW)
        self.assertEqual(result["source_sha256"], DIGEST)
        self.assertNotIn("provenance", result)

    def test_get_rejects_creation_status_even_with_valid_packet(self):
        calls = []
        def transport(req, timeout):
            calls.append(req.get_method())
            response = Response({"tenant_id": TENANT, "run_id": RUN,
                                 "external_id": DRAFT["external_id"],
                                 "source_sha256": DIGEST,
                                 "source_base64": DRAFT["payload"]["source_packet_base64"]})
            response.status = 201
            return response
        with self.assertRaisesRegex(ValueError, "rejected request"):
            self.make(transport).read_source(TENANT, RUN, DRAFT["external_id"])
        self.assertEqual(calls, ["GET"])

    def test_source_only_rejects_tampered_bytes(self):
        def transport(req, timeout):
            return Response({"tenant_id": TENANT, "run_id": RUN,
                             "external_id": DRAFT["external_id"],
                             "source_sha256": DIGEST,
                             "source_base64": base64.b64encode(b"tampered").decode()})
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.make(transport).read_source(TENANT, RUN, DRAFT["external_id"])

    def test_rejects_oversized_submit_encoding_before_network(self):
        requests = []
        def transport(req, timeout):
            requests.append(req)
            raise AssertionError("oversized draft must not be sent")
        draft = {**DRAFT, "payload": {
            **DRAFT["payload"], "source_packet_base64": "A" * 87385}}
        with self.assertRaisesRegex(ValueError, "oversized source encoding"):
            self.make(transport).submit(TENANT, RUN, "a" * 64, draft)
        self.assertEqual(requests, [])

    def test_source_only_rejects_malformed_and_oversized_readback(self):
        for encoded in ("!", base64.b64encode(b"x" * 65537).decode(), ""):
            with self.subTest(encoded_length=len(encoded)):
                def transport(req, timeout):
                    return Response({"tenant_id": TENANT, "run_id": RUN,
                        "external_id": DRAFT["external_id"],
                        "source_sha256": DIGEST, "source_base64": encoded})
                with self.assertRaises(ValueError):
                    self.make(transport).read_source(TENANT, RUN, DRAFT["external_id"])

    def test_rejects_non_origin_url_and_nonfinite_timeout(self):
        for url in ("https://example.test/foreign", "https://example.test/foreign/",
                    "https://example.test?route=foreign", "https://user@example.test"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                EnterpriseObservedHTTPAdapter(base_url=url,
                    bearer_token="x", authorization=AUTH)
        for timeout in (float("nan"), float("inf"), float("-inf"), True):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                EnterpriseObservedHTTPAdapter(base_url="https://example.test",
                    bearer_token="x", authorization=AUTH, timeout=timeout)

    def test_redirect_is_rejected_before_forwarding_bearer(self):
        handler = _RejectRedirects()
        from urllib.request import Request
        req = Request("https://enterprise.example.test/internal/observed-evidence",
                      headers={"Authorization": "Bearer sensitive"})
        with self.assertRaisesRegex(ValueError, "redirect forbidden"):
            handler.redirect_request(req, None, 307, "Temporary Redirect",
                                     {"Location": "https://foreign.example.test/steal"},
                                     "https://foreign.example.test/steal")

    def test_requires_https_and_independent_authorization(self):
        with self.assertRaises(ValueError):
            EnterpriseObservedHTTPAdapter(base_url="http://localhost:8000",
                bearer_token="x", authorization=AUTH)
        with self.assertRaises(ValueError):
            EnterpriseObservedHTTPAdapter(base_url="https://example.test",
                bearer_token="x", authorization={**AUTH, "authorized": 1})


if __name__ == "__main__":
    unittest.main()
