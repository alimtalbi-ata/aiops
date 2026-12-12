"""QA-only transport for a synthetic Storage P2b proof inside signed Evidence.

The receiver must bind the process to the exact disposable Evidence container.
No Docker access, configurable endpoint, credential, or action route here.
Input and output stay on the private coordinator's pipes, not public logs.
"""
import base64
import hashlib
from http.client import HTTPConnection
import json
import re
import sys

SOURCE = "aiops-storage-sim-lab/v1"
LIMIT = 65536
_RUN = r"RUN-[A-F0-9]{16}"
_EVD = r"EVD-[A-F0-9]{16}"
_HEX = r"[a-f0-9]{64}"
_KEYS = {"source", "external_id", "observed_at", "claim", "confidence", "provenance", "payload"}


class Refused(ValueError):
    """Fixed diagnostic only; never forwards an HTTP body."""


def need(ok, reason):
    if not ok:
        raise Refused(reason)


def matches(x, pattern):
    return type(x) is str and re.fullmatch(pattern, x) is not None


def strict_object(pairs):
    out = {}
    for k, v in pairs:
        need(k not in out, "invalid_json_shape")
        out[k] = v
    return out


def _json(raw):
    need(0 < len(raw) <= LIMIT, "invalid_json_size")
    try:
        value = json.loads(raw, object_pairs_hook=strict_object)
    except (UnicodeError, RecursionError, ValueError):
        raise Refused("invalid_json_shape") from None
    need(type(value) is dict, "invalid_json_shape")
    return value


def request(method, path, body=None):
    connection = HTTPConnection("127.0.0.1", 812, timeout=3)
    try:
        connection.request(method, path, body=body,
                           headers={"Accept": "application/json", "Content-Type": "application/json"})
        response = connection.getresponse()
        need(response.status == 200 and
             (response.getheader("Content-Type") or "").split(";")[0] == "application/json",
             "evidence_http_refused")
        return _json(response.read(LIMIT+1))
    except (OSError, TimeoutError):
        raise Refused("evidence_http_unavailable") from None
    finally:
        connection.close()


def bound(row, rid):
    origin, payload = row.get("provenance"), row.get("payload")
    need(row.get("source") == SOURCE and type(origin) is dict and type(payload) is dict
         and origin.get("synthetic") is True
         and origin.get("run_id") == payload.get("run_id") == rid
         and matches(payload.get("sim_run_id"), _RUN) and payload["sim_run_id"] != rid
         and origin.get("sim_run_id") == payload["sim_run_id"]
         and payload.get("production_authorized") is False
         and payload.get("physical_io_verified") is False
         and matches(payload.get("input_sha256"), _HEX)
         and origin.get("input_sha256") == payload["input_sha256"],
         "evidence_run_binding_refused")
    need(matches(payload.get("incident_id"), r"INC-[A-Za-z0-9-]{1,90}")
         and matches(payload.get("profile"), r"[a-z0-9][a-z0-9-]{0,40}")
         and payload.get("target") in ("lab-array-01", "lab-nas-share-01")
         and type(payload.get("revision")) is int and 0 < payload["revision"] <= 2**53-1
         and matches(payload.get("simulator_instance"), r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"),
         "evidence_scope_refused")
    for field in ("incident_id", "profile", "target", "revision", "simulator_instance"):
        need(field in payload and origin.get(field) == payload[field], "evidence_scope_refused")
    packet = payload.get("source_packet_base64")
    need(type(packet) is str and 0 < len(packet) <= LIMIT, "evidence_packet_refused")
    try:
        original = base64.b64decode(packet, validate=True)
    except (ValueError, UnicodeError):
        raise Refused("evidence_packet_refused") from None
    need(hashlib.sha256(original).hexdigest() == payload["input_sha256"], "evidence_packet_refused")


def serve(envelope, http=request):
    """One bounded operation, never retries on unknown or partial responses."""
    op, rid = envelope.get("op"), envelope.get("run_id")
    need(matches(rid, _RUN), "invalid_run")
    if op == "append":
        need(set(envelope) == {"op", "run_id", "document"}
             and type(envelope["document"]) is dict and set(envelope["document"]) == _KEYS,
             "invalid_append")
        doc = envelope["document"]
        bound(doc, rid)
        raw = json.dumps(doc, allow_nan=False, separators=(",", ":")).encode()
        need(len(raw) <= LIMIT, "invalid_json_size")
        result = http("POST", "/api/evidence", raw)
        need(matches(result.get("evidence_id"), _EVD) and matches(result.get("payload_hash"), _HEX)
             and (result.get("synthetic") is True or result.get("deduplicated") is True),
             "invalid_append_reply")
        return {k:result[k] for k in ("evidence_id", "payload_hash", "synthetic", "deduplicated") if k in result}
    if op == "read":
        eid = envelope.get("evidence_id")
        need(set(envelope) == {"op", "run_id", "evidence_id"} and matches(eid, _EVD), "invalid_read")
        result = http("GET", "/api/evidence/"+eid)
        need(result.get("evidence_id") == eid and matches(result.get("payload_hash"), _HEX),
             "invalid_readback")
        bound(result, rid)
        return result
    raise Refused("invalid_operation")


if __name__ == "__main__":
    try:
        print(json.dumps(serve(_json(sys.stdin.buffer.read(LIMIT+1))), allow_nan=False, separators=(",", ":")))
    except Refused as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
    except Exception:
        print("evidence_transport_error", file=sys.stderr)
        sys.exit(2)
