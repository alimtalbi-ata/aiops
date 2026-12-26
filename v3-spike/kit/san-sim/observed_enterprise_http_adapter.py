"""Opt-in Demo-to-Enterprise observed Evidence HTTP adapter.

The caller supplies a trusted, independently obtained tenant/Core Run authorization
and a short-lived Enterprise-issued Bearer token. Never infer authorization from
the token or the Demo simulator. One HTTP request per submit, no retries.
"""
import base64
import hashlib
import json
import math
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Enterprise receiver redirect forbidden")


class EnterpriseObservedHTTPAdapter:
    def __init__(self, *, base_url, bearer_token, authorization, timeout=5,
                 transport=None):
        parsed = urlsplit(base_url)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username
                or parsed.password or parsed.path not in ("", "/")
                or parsed.query or parsed.fragment):
            raise ValueError("Enterprise receiver requires explicit HTTPS origin")
        if not isinstance(bearer_token, str) or not bearer_token or any(
                c.isspace() for c in bearer_token):
            raise ValueError("invalid Enterprise bearer token")
        if type(authorization) is not dict or set(authorization) != {
                "tenant_id", "core_run_id", "authorized"} or authorization[
                "authorized"] is not True:
            raise ValueError("independent Enterprise authorization required")
        if (type(timeout) not in (int, float) or not math.isfinite(timeout)
                or not 0 < timeout <= 30):
            raise ValueError("invalid finite timeout")
        self.base_url = base_url.rstrip("/") + "/internal/observed-evidence"
        self.token = bearer_token
        self.authorization = dict(authorization)
        self.timeout = timeout
        self.transport = transport or build_opener(_RejectRedirects()).open

    def authorize(self, tenant_id, core_run_id):
        if (self.authorization["tenant_id"] != tenant_id
                or self.authorization["core_run_id"] != core_run_id):
            raise ValueError("Enterprise scope mismatch")
        return dict(self.authorization)

    def _request(self, method, path, body=None):
        headers = {"Authorization": "Bearer " + self.token}
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(self.base_url + path, method=method, headers=headers,
                          data=(json.dumps(body, separators=(",", ":")).encode()
                                if body is not None else None))
        with self.transport(request, timeout=self.timeout) as response:
            if response.status not in ((200,) if method == "GET" else (200, 201)):
                raise ValueError("Enterprise receiver rejected request")
            raw = response.read(262145)
        if len(raw) > 262144:
            raise ValueError("oversized Enterprise response")
        result = json.loads(raw)
        if type(result) is not dict:
            raise ValueError("invalid Enterprise response")
        return result

    def submit(self, tenant_id, core_run_id, idempotency_key, evidence_request):
        self.authorize(tenant_id, core_run_id)
        if not isinstance(evidence_request, dict):
            raise ValueError("invalid observed draft")
        payload = evidence_request.get("payload")
        if not isinstance(payload, dict):
            raise ValueError("invalid observed payload")
        external_id = evidence_request.get("external_id")
        digest = payload.get("input_sha256")
        source = payload.get("source_packet_base64")
        if (not isinstance(external_id, str) or not external_id
                or not isinstance(digest, str) or len(digest) != 64
                or not isinstance(source, str) or not source
                or not isinstance(idempotency_key, str) or len(idempotency_key) != 64):
            raise ValueError("invalid observed identity")
        if len(source) > 87384:
            raise ValueError("oversized source encoding")
        try:
            raw = base64.b64decode(source, validate=True)
        except (ValueError, base64.binascii.Error) as exc:
            raise ValueError("invalid source encoding") from exc
        if not raw or len(raw) > 65536 or hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("source digest mismatch")
        result = self._request("POST", "", {
            "tenant_id": tenant_id, "run_id": core_run_id,
            "external_id": external_id, "source_base64": source,
            "source_sha256": digest, "idempotency_key": idempotency_key})
        if (type(result.get("evidence_id")) is not str
                or not result["evidence_id"]
                or type(result.get("inserted")) is not bool):
            raise ValueError("unverified Enterprise acknowledgement")
        return {"tenant_id": tenant_id, "core_run_id": core_run_id,
                "external_id": external_id, "source_sha256": digest,
                "idempotency_key": idempotency_key,
                "evidence_id": result["evidence_id"], "inserted": result["inserted"]}

    def read_source(self, tenant_id, core_run_id, external_id):
        self.authorize(tenant_id, core_run_id)
        path = "/" + "/".join(quote(part, safe="") for part in
                               (tenant_id, core_run_id, external_id))
        result = self._request("GET", path)
        if (result.get("tenant_id") != tenant_id
                or result.get("run_id") != core_run_id
                or result.get("external_id") != external_id
                or not isinstance(result.get("source_sha256"), str)
                or not isinstance(result.get("source_base64"), str)):
            raise ValueError("foreign or malformed Enterprise readback")
        encoded = result["source_base64"]
        if len(encoded) > 87384:
            raise ValueError("oversized Enterprise source readback")
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, base64.binascii.Error) as exc:
            raise ValueError("invalid Enterprise source readback encoding") from exc
        if not raw or len(raw) > 65536:
            raise ValueError("invalid Enterprise source readback size")
        if hashlib.sha256(raw).hexdigest() != result["source_sha256"]:
            raise ValueError("Enterprise readback digest mismatch")
        return {"tenant_id": tenant_id, "core_run_id": core_run_id,
                "external_id": external_id, "source_sha256": result["source_sha256"],
                "source_bytes": raw, "evidence_id": result.get("evidence_id")}

    def verify_acknowledged_source(self, acknowledgement):
        """Read back a prior Enterprise acknowledgement without another POST.

        This verifies original source bytes and the persisted Evidence identity,
        not E17 provenance, Core incident admission, or tenant ACL qualification.
        """
        if (type(acknowledgement) is not dict
                or acknowledgement.get("tenant_id") != self.authorization["tenant_id"]
                or acknowledgement.get("core_run_id") != self.authorization["core_run_id"]
                or type(acknowledgement.get("external_id")) is not str
                or not acknowledgement["external_id"]
                or type(acknowledgement.get("source_sha256")) is not str
                or len(acknowledgement["source_sha256"]) != 64
                or any(c not in "0123456789abcdef" for c in acknowledgement["source_sha256"])
                or type(acknowledgement.get("evidence_id")) is not str
                or not acknowledgement["evidence_id"]
                or len(acknowledgement["evidence_id"]) > 256):
            raise ValueError("untrusted Enterprise acknowledgement")
        observed = self.read_source(
            acknowledgement["tenant_id"], acknowledgement["core_run_id"],
            acknowledgement["external_id"])
        if (observed["source_sha256"] != acknowledgement["source_sha256"]
                or observed["evidence_id"] != acknowledgement["evidence_id"]):
            raise ValueError("Enterprise acknowledgement/readback mismatch")
        return {"source_readback_verified": True,
                "evidence_id": observed["evidence_id"],
                "source_sha256": observed["source_sha256"],
                "source_to_core_provenance_verified": False,
                "tenant_acl_qualified": False}

    def verify_three_phase_sources(self, acknowledgements):
        """Reconcile three stored source receipts for a read-only operator view.

        Ordered inputs are BASELINE, DEGRADED, RESTORED. This does not claim
        E17-to-Core provenance, tenant ACL qualification or Core admission.
        """
        if type(acknowledgements) is not list or len(acknowledgements) != 3:
            raise ValueError("three Enterprise source receipts required")
        phases = ("BASELINE", "DEGRADED", "RESTORED")
        seen_external, seen_evidence, seen_digest = set(), set(), set()
        for phase, receipt in zip(phases, acknowledgements, strict=True):
            if (type(receipt) is not dict or receipt.get("phase") != phase
                    or receipt.get("tenant_id") != self.authorization["tenant_id"]
                    or receipt.get("core_run_id") != self.authorization["core_run_id"]
                    or type(receipt.get("source_sha256")) is not str
                    or len(receipt["source_sha256"]) != 64
                    or any(c not in "0123456789abcdef" for c in receipt["source_sha256"])
                    or type(receipt.get("external_id")) is not str
                    or not receipt["external_id"]
                    or type(receipt.get("evidence_id")) is not str
                    or not receipt["evidence_id"]
                    or len(receipt["evidence_id"]) > 256
                    or receipt["external_id"] in seen_external
                    or receipt["evidence_id"] in seen_evidence
                    or receipt["source_sha256"] in seen_digest):
                raise ValueError("duplicate or unordered Enterprise source receipt")
            seen_external.add(receipt["external_id"])
            seen_evidence.add(receipt["evidence_id"])
            seen_digest.add(receipt["source_sha256"])
        verified = [self.verify_acknowledged_source(receipt)
                    for receipt in acknowledgements]
        return {"schema": "aiops.demo.enterprise-three-phase-readback.v1",
                "phases": [{"phase": phase, "external_id": receipt["external_id"],
                            "evidence_id": result["evidence_id"],
                            "source_sha256": result["source_sha256"]}
                           for phase, receipt, result in zip(
                               phases, acknowledgements, verified, strict=True)],
                "source_readback_verified": True,
                "source_to_core_provenance_verified": False,
                "source_evidence_attached_to_core": False,
                "tenant_acl_qualified": False,
                "core_admitted": False}

    def read(self, tenant_id, core_run_id, external_id):
        self.read_source(tenant_id, core_run_id, external_id)
        # Enterprise stores original packet bytes; Demo expects the entire draft.
        # The packet is not the draft, so a separate verified envelope store is
        # required to reconstruct provenance. Never fabricate that envelope.
        raise ValueError("Enterprise source packet lacks Demo draft provenance envelope")
