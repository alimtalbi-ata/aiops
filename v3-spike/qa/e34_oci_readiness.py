"""Read back an existing E34 measured report from a disposable source LAB.

Pass the actual ephemeral loopback origin with --origin. For installed OCI
GAMMA, use v3-spike/kit/e34_oci_http_smoke.py instead: that check verifies
Core/Evidence only, and neither check qualifies an installation.
The filename is retained for existing imports.
"""
import argparse
import json
import re
import urllib.error
import urllib.request

RUN = re.compile(r"RUN-[A-F0-9]{16}\Z")
EVD = re.compile(r"EVD-[A-F0-9]{16}\Z")
MEDIA_KEYS = frozenset({"products/1/image.png", "products/1/description.txt", "products/1/demo.mp4"})
SHA256 = re.compile(r"[0-9a-f]{64}")


def media_index(rows, status, phase):
    """Match the three NovaShop objects by key, independently of response order."""
    if type(rows) is not list or len(rows) != len(MEDIA_KEYS):
        raise ValueError("invalid media count: " + phase)
    result = {}
    for row in rows:
        key = row.get("key") if isinstance(row, dict) else None
        if not isinstance(key, str) or key not in MEDIA_KEYS or key in result:
            raise ValueError("invalid media identity: " + phase)
        if type(row.get("status")) is not int or row["status"] != status:
            raise ValueError("unverified media phase: " + phase)
        if status == 200:
            digest, size = row.get("sha256"), row.get("bytes")
            if (not isinstance(digest, str) or not SHA256.fullmatch(digest)
                    or type(size) is not int or size <= 0):
                raise ValueError("invalid media fingerprint: " + phase)
            result[key] = (digest, size)
        else:
            # Error bodies are not the original media.
            result[key] = None
    return result


def assess(payload, run_id):
    if type(payload) is not dict or type(run_id) is not str or not RUN.fullmatch(run_id):
        raise ValueError("invalid E34 response")
    if (payload.get("classification") != "E34_INDEPENDENT_SAMPLE_LAB"
            or payload.get("result") != "PASS"
            or payload.get("production_authorized") is not False
            or payload.get("operational_decision") != "DENY"):
        raise ValueError("unqualified E34 response")
    snapshot = payload.get("snapshot")
    if type(snapshot) is not dict or type(snapshot.get("run")) is not dict or snapshot["run"].get("run_id") != run_id:
        raise ValueError("foreign Run")
    rows = snapshot.get("evidence")
    if type(rows) is not list or len(rows) != 3 or any(type(r) is not dict or r.get("run_id") != run_id or not isinstance(r.get("evidence_id"), str) or not EVD.fullmatch(r["evidence_id"]) for r in rows):
        raise ValueError("foreign Evidence")
    if {r.get("observation_role") for r in rows} != {"BASELINE", "FAULT", "REFRESH"} or len({r["evidence_id"] for r in rows}) != 3:
        raise ValueError("invalid Evidence roles")
    observations = snapshot.get("observations")
    if type(observations) is not dict:
        raise ValueError("missing live observations")
    fault = observations.get("FAULT", {})
    if type(fault) is not dict or type(fault.get("s3")) is not dict or fault["s3"].get("scenario_id") != "NOVASHOP_S3_DOWN" or fault["s3"].get("triggered") is not True:
        raise ValueError("unverified S3 fault")
    before = media_index(payload.get("before"), 200, "before")
    media_index(fault.get("media"), 503, "fault")
    after = media_index(payload.get("after"), 200, "after")
    if before != after:
        raise ValueError("restored media differ from baseline")
    return {"readiness": "E34_LIVE_READBACK_VERIFIED", "run_id": run_id,
            "evidence_ids": [r["evidence_id"] for r in rows],
            "production_authorized": False, "worker_temporal_verified": False,
            "oci_installation_verified": False}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Do not follow an upstream Location before verifying the response."""
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def local_open(request, timeout):
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect()).open(request, timeout=timeout)


def probe(origin, run_id, opener=local_open):
    if type(run_id) is not str or not RUN.fullmatch(run_id) or type(origin) is not str or not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", origin):
        raise ValueError("only explicit loopback origin and canonical Run allowed")
    port = int(origin.rsplit(":", 1)[1])
    if not 1 <= port <= 65535 or port == 18080:
        raise ValueError("use the measured LAB port; for installed OCI GAMMA use e34_oci_http_smoke.py")
    request = urllib.request.Request(origin + "/api/v1/e34/measured-run/" + run_id,
                                     headers={"Accept": "application/json"}, method="GET")
    with opener(request, timeout=5) as response:
        if response.status != 200 or response.geturl() != request.full_url or response.headers.get_content_type() != "application/json":
            raise ValueError("live E34 endpoint unavailable")
        raw = response.read(65537)
        if len(raw) > 65536:
            raise ValueError("oversized live response")
    return assess(json.loads(raw), run_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True, help="actual loopback origin of the disposable measured LAB")
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    try:
        result = probe(args.origin, args.run)
        print(json.dumps(result, sort_keys=True))
    except (ValueError, KeyError, TypeError, urllib.error.URLError, json.JSONDecodeError) as exc:
        print(json.dumps({"readiness": "E34_MEASURED_LAB_NOT_LINKED", "reason": str(exc),
                          "production_authorized": False}, sort_keys=True))
        raise SystemExit(2)


if __name__ == "__main__":
    main()
