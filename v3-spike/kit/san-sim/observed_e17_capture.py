"""Private handoff from a completed storage_play.py capture to the E17 provisioner.

The caller supplies a trusted binary stream and its independently retained file
digest. This is data validation only. It never grants access or performs I/O
against Enterprise.
"""
import base64
import hashlib
import json

from observed_e17_dossier import SCENARIO
from storage_play_binding import bind_play_receipt

MAX_BYTES = 524288


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("ambiguous simulator receipt")
        result[key] = value
    return result


def _number(value):
    raise ValueError("unexpected floating point field in receipt")


def load_ontap_capture(stream, *, file_sha256):
    """Return original play plus its canonical digest for record_exchange()."""
    raw = stream.read(MAX_BYTES + 1)
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("invalid capture size")
    if type(file_sha256) is not str or hashlib.sha256(raw).hexdigest() != file_sha256:
        raise ValueError("simulator file digest mismatch")
    receipt = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                         parse_constant=_number, parse_float=_number)
    binding = bind_play_receipt(receipt, SCENARIO)
    if (receipt.get("classification") != "SYNTHETIC_LAB_OBSERVATIONS"
            or receipt.get("last_observed_phase") != "RESTORED"):
        raise ValueError("completed simulator capture required")
    for phase in receipt["phases"]:
        request = phase["draft"]["evidence_request"]
        payload = request["payload"]
        packet = json.loads(base64.b64decode(payload["source_packet_base64"], validate=True))
        if (not request.get("observed_at") or type(request["observed_at"]) is not str
                or any(doc.get("target") != "lab-array-01"
                       for doc in (request["provenance"], payload, packet))):
            raise ValueError("unexpected observer target or missing observation time")
    return dict(receipt=receipt, expected_sha256=binding["play_receipt_sha256"])
