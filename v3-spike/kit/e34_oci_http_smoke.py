"""Operator smoke for an already installed OCI LAB GAMMA, read-only.

Usage: python3 e34_oci_http_smoke.py RUN-0123456789ABCDEF
Requires a pre-existing, same-Run three-Evidence E34 ingestion; never seeds data.
"""
import json
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request

BASE = "http://127.0.0.1:18080/api/v1/e34/oci-live/"
RUN = re.compile(r"RUN-[A-F0-9]{16}\Z")
ROLES = {"BASELINE", "FAULT", "REFRESH"}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(path):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(Request(BASE + path, headers={"Accept": "application/json"}), timeout=5) as response:
            status = response.status
            if response.geturl() != BASE + path or 300 <= status < 400:
                raise ValueError("redirect refused")
            raw = response.read(65537)
    except HTTPError as exc:
        with exc:
            status = exc.code
            if exc.geturl() != BASE + path or 300 <= status < 400:
                raise ValueError("redirect refused") from exc
            raw = exc.read(65537)
    if len(raw) > 65536:
        raise ValueError("oversized response")
    return status, json.loads(raw)

def verify(run_id, fetch=request):
    if type(run_id) is not str or RUN.fullmatch(run_id) is None:
        raise ValueError("canonical E34 Run required")
    status, payload = fetch(run_id)
    if (status != 200 or type(payload) is not dict
            or payload.get("classification") != "E34_OCI_LIVE_CORE_EVIDENCE"
            or payload.get("run_id") != run_id
            or payload.get("core_authenticated") is not True
            or payload.get("evidence_live_readback") is not True
            or payload.get("production_authorized") is not False
            or payload.get("operational_decision") != "DENY"
            or payload.get("worker_temporal_verified") is not False
            or payload.get("e34_full_report_verified") is not False
            or type(payload.get("evidence_ids")) is not dict
            or set(payload["evidence_ids"]) != ROLES
            or len(set(payload["evidence_ids"].values())) != 3
            or not all(type(v) is str and re.fullmatch(r"EVD-[A-F0-9]{16}", v)
                       for v in payload["evidence_ids"].values())):
        raise ValueError("live OCI evidence not qualified")
    foreign = "RUN-FFFFFFFFFFFFFFFF" if run_id != "RUN-FFFFFFFFFFFFFFFF" else "RUN-0000000000000000"
    denied, _ = fetch(foreign)
    if denied != 503:
        raise ValueError("foreign Run must fail closed")
    return {"result": "PASS", "classification": "E34_OCI_CORE_EVIDENCE_HTTP_SMOKE",
            "run_id": run_id, "evidence_ids": payload["evidence_ids"],
            "foreign_run_denied": True, "oci_installation_verified": False,
            "worker_temporal_verified": False, "production_authorized": False}

if __name__ == "__main__":
    try:
        print(json.dumps(verify(sys.argv[1] if len(sys.argv) == 2 else None), sort_keys=True))
    except (ValueError, URLError, OSError) as exc:
        print(json.dumps({"result": "FAIL", "reason": type(exc).__name__,
                          "production_authorized": False}))
        raise SystemExit(2)
