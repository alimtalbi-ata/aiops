"""Bounded E36 synthetic evidence retrieval.

Never grants operational authority.
Never returns unverified partial evidence.
"""

import base64
import hashlib
import hmac
import json
import re
from time import monotonic

from bounded_http_transport import get_e36_evidence_page

MAX_BYTES = 10485760
PAGE_SIZE = 16384
MAX_PAGES = 640


def retrieve_verified_evidence(
    port, token, run_id, evidence_id, expected_hash,
    *, byte_budget=65536, deadline_seconds=30
):
    if (
        not isinstance(run_id, str)
        or re.fullmatch(r"RUN-[A-F0-9]{16}", run_id) is None
        or not isinstance(evidence_id, str)
        or re.fullmatch(r"EVD-[A-F0-9]{16}", evidence_id) is None
        or not isinstance(expected_hash, str)
        or re.fullmatch(r"[a-f0-9]{64}", expected_hash) is None
        or type(byte_budget) is not int
        or not 1 <= byte_budget <= MAX_BYTES
        or type(deadline_seconds) is not int
        or not 1 <= deadline_seconds <= 60
    ):
        raise ValueError("invalid E36 retrieval parameters")

    deadline = monotonic() + deadline_seconds
    data = bytearray()
    total = None

    for _ in range(MAX_PAGES):
        if monotonic() >= deadline:
            raise ValueError("E36 retrieval deadline")

        offset = len(data)

        page = get_e36_evidence_page(
            port, token, run_id, evidence_id,
            offset=offset,
            page_size=min(PAGE_SIZE, byte_budget - offset),
            timeout=min(5, max(0.001, deadline - monotonic()))
        )

        if monotonic() >= deadline:
            raise ValueError("E36 retrieval deadline")

        if (
            type(page) is not dict
            or page.get("classification") != "SYNTHETIC_E36_READBACK"
            or page.get("run_id") != run_id
            or page.get("evidence_id") != evidence_id
            or page.get("payload_hash") != expected_hash
            or page.get("operational_decision") != "DENY"
            or page.get("production_authorized") is not False
            or type(page.get("offset")) is not int
            or page["offset"] != offset
            or type(page.get("total_bytes")) is not int
            or not 1 <= page["total_bytes"] <= MAX_BYTES
            or type(page.get("complete")) is not bool
        ):
            raise ValueError("invalid E36 evidence page")

        if total is None:
            total = page["total_bytes"]
        elif total != page["total_bytes"]:
            raise ValueError("E36 evidence size changed")

        if total > byte_budget:
            return {
                "classification": "SYNTHETIC_E36_CONTEXT",
                "status": "BUDGET_EXCEEDED",
                "run_id": run_id,
                "evidence_id": evidence_id,
                "payload_hash": expected_hash,
                "total_bytes": total,
                "payload": None,
                "integrity_verified": False,
                "operational_decision": "DENY",
                "production_authorized": False
            }

        encoded = page.get("chunk_base64")

        if not isinstance(encoded, str):
            raise ValueError("invalid E36 encoding")

        chunk = base64.b64decode(encoded, validate=True)

        if (
            not chunk
            or len(chunk) > min(PAGE_SIZE, byte_budget)
            or len(data) + len(chunk) > total
        ):
            raise ValueError("invalid E36 chunk size")

        data.extend(chunk)

        if page["complete"]:
            if (
                len(data) != total
                or page.get("next_offset") is not None
            ):
                raise ValueError("incomplete E36 evidence")
            break

        if (
            type(page.get("next_offset")) is not int
            or page["next_offset"] != len(data)
            or len(data) >= total
        ):
            raise ValueError("invalid E36 pagination")
    else:
        raise ValueError("E36 page limit exceeded")

    actual_hash = hashlib.sha256(data).hexdigest()

    if not hmac.compare_digest(actual_hash, expected_hash):
        raise ValueError("E36 evidence integrity failure")

    payload = json.loads(data.decode("utf-8"))

    if type(payload) is not dict:
        raise ValueError("invalid E36 evidence payload")

    return {
        "classification": "SYNTHETIC_E36_CONTEXT",
        "status": "VERIFIED",
        "run_id": run_id,
        "evidence_id": evidence_id,
        "payload_hash": actual_hash,
        "total_bytes": total,
        "payload": payload,
        "integrity_verified": True,
        "operational_decision": "DENY",
        "production_authorized": False
    }
