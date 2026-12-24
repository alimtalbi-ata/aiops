"""HTTP transport for isolated synthetic fixtures, not Enterprise authorization."""
import http.client
import json
import re


class LoopbackFixtureTransport:
    def __init__(self, port):
        if type(port) is not int or not 1024 <= port <= 65535:
            raise ValueError("Invalid fixture port")
        self.port = port

    def _request(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(method, path, body=body, headers={"Content-Type": "application/json",
                         "Accept": "application/json"})
            response = conn.getresponse()
            if response.status not in (200, 201):
                raise ValueError("Fixture HTTP status: " + str(response.status))
            raw = response.read(65537)
            if len(raw) > 65536:
                raise ValueError("Fixture response too large")
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ValueError("Invalid fixture response")
            return result
        finally:
            conn.close()

    def submit(self, item):
        if item.get("provenance", {}).get("synthetic") is not True:
            raise ValueError("Synthetic fixture required")
        return self._request("POST", "/api/evidence", json.dumps(item, allow_nan=False))

    def read(self, evidence_id):
        if not re.fullmatch(r"EVD-[A-Za-z0-9-]{1,124}", evidence_id):
            raise ValueError("Invalid evidence identity")
        return self._request("GET", "/api/evidence/" + evidence_id)
