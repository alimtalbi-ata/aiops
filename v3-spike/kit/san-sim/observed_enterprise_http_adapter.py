"""Optional Demo-only HTTP transport for the Enterprise observed Evidence API.

The Enterprise server independently authenticates the Bearer token and checks
tenant/Core Run ownership. Local authorize() is only a configuration preflight,
NOT an authorization decision or a claim that the server approved the scope.
No retry is performed, including after an ambiguous network failure.
"""
import base64
import copy
import hashlib
import json
from urllib import request, error
from urllib.parse import quote, urlsplit


class EnterpriseObservedHTTPAdapter:
    def __init__(self, *, base_url, bearer_token, timeout=5, source_items=()):
        parsed = urlsplit(base_url)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username
                or parsed.password or parsed.query or parsed.fragment
                or parsed.path not in ("", "/")):
            raise ValueError("Enterprise HTTPS origin required")
        if not isinstance(bearer_token, str) or not bearer_token or any(
                char.isspace() for char in bearer_token):
            raise ValueError("explicit service Bearer token required")
        if type(timeout) not in (int, float) or not 0 < timeout <= 30:
            raise ValueError("bounded timeout required")
        self.origin = base_url.rstrip("/")
        self.token = bearer_token
        self.timeout = timeout
        self._submitted = {}
        self._sources = {}
        for item in source_items:
            if not isinstance(item, dict) or not isinstance(item.get('external_id'), str):
                raise ValueError('invalid original source binding')
            key = item['external_id']
            if key in self._sources:
                raise ValueError('duplicate original source binding')
            self._sources[key] = copy.deepcopy(item)

    def authorize(self, tenant_id, core_run_id):
        # The real authorization check occurs on Enterprise for EVERY HTTP call.
        if not isinstance(tenant_id, str) or not isinstance(core_run_id, str):
            raise ValueError("invalid scope")
        return {"tenant_id": tenant_id, "core_run_id": core_run_id,
                "authorized": True}

    def _call(self, method, path, body=None):
        data = None if body is None else json.dumps(
            body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        req = request.Request(
            self.origin + path, data=data, method=method,
            headers={"Authorization": "Bearer " + self.token,
                     "Accept": "application/json",
                     **({"Content-Type": "application/json"} if data is not None else {})})
        with request.urlopen(req, timeout=self.timeout) as response:
            if response.status != 200:
                raise ValueError("unexpected Enterprise HTTP response")
            return json.loads(response.read(262144).decode())

    def submit(self, tenant_id, core_run_id, idempotency_key, item):
        packet = base64.b64decode(item["payload"]["source_packet_base64"], validate=True)
        digest = hashlib.sha256(packet).hexdigest()
        if digest != item["payload"]["input_sha256"]:
            raise ValueError("source packet digest mismatch")
        body = {"tenant_id": tenant_id, "run_id": core_run_id,
                "external_id": item["external_id"],
                "source_base64": base64.b64encode(packet).decode(),
                "source_sha256": digest, "idempotency_key": idempotency_key}
        result = self._call("POST", "/internal/observed-evidence", body)
        if (not isinstance(result, dict) or not isinstance(result.get("evidence_id"), str)
                or not result["evidence_id"] or type(result.get("inserted")) is not bool):
            raise ValueError("unverified Enterprise write response")
        # Acknowledgement binds to the request; independent GET validates storage.
        self._submitted[(tenant_id, core_run_id, item["external_id"])] = copy.deepcopy(item)
        return {"tenant_id": tenant_id, "core_run_id": core_run_id,
                "external_id": item["external_id"], "source_sha256": digest,
                "idempotency_key": idempotency_key, "evidence_id": result["evidence_id"]}

    def read(self, tenant_id, core_run_id, external_id):
        path = "/internal/observed-evidence/" + "/".join(
            quote(v, safe="") for v in (tenant_id, core_run_id, external_id))
        result = self._call("GET", path)
        expected = self._submitted.get((tenant_id, core_run_id, external_id)) or self._sources.get(external_id)
        if expected is None:
            raise ValueError("no locally bound source; cannot reconstruct readback")
        original = base64.b64decode(expected["payload"]["source_packet_base64"], validate=True)
        if hashlib.sha256(original).hexdigest() != expected["payload"]["input_sha256"]:
            raise ValueError("local original source binding digest mismatch")
        returned = base64.b64decode(result["source_base64"], validate=True)
        if (result.get("tenant_id") != tenant_id or result.get("run_id") != core_run_id
                or result.get("external_id") != external_id
                or returned != original
                or result.get("source_sha256") != hashlib.sha256(original).hexdigest()):
            raise ValueError("Enterprise original-byte readback mismatch")
        return copy.deepcopy(expected)
