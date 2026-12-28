"""Shared bounded evidence context for synthetic LAB inference."""

import hashlib
import json
import re

MAX_CONTEXT_BYTES = 65536
MAX_REFERENCES = 20


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False
    ).encode("utf-8")


def build_context(run_id, results, *, byte_budget=32768):
    if (
        not isinstance(run_id, str)
        or re.fullmatch(r"RUN-[A-F0-9]{16}", run_id) is None
        or type(results) is not list
        or len(results) > MAX_REFERENCES
        or type(byte_budget) is not int
        or not 1 <= byte_budget <= MAX_CONTEXT_BYTES
    ):
        raise ValueError("invalid E36 context scope")

    context = {
        "classification": "SYNTHETIC_E36_MODEL_CONTEXT",
        "run_id": run_id,
        "operational_decision": "DENY",
        "production_authorized": False,
        "items": [],
        "omitted": []
    }

    seen = set()

    for item in results:
        if (
            type(item) is not dict
            or item.get("classification") != "SYNTHETIC_E36_CONTEXT"
            or item.get("run_id") != run_id
            or item.get("operational_decision") != "DENY"
            or item.get("production_authorized") is not False
        ):
            raise ValueError("foreign E36 evidence")

        eid = item.get("evidence_id")
        digest = item.get("payload_hash")

        if (
            not isinstance(eid, str)
            or re.fullmatch(r"EVD-[A-F0-9]{16}", eid) is None
            or eid in seen
            or not isinstance(digest, str)
            or re.fullmatch(r"[a-f0-9]{64}", digest) is None
        ):
            raise ValueError("invalid E36 reference")

        seen.add(eid)

        ref = {
            "evidence_id": eid,
            "payload_hash": digest
        }

        if item.get("status") == "BUDGET_EXCEEDED":
            if (
                item.get("payload") is not None
                or item.get("integrity_verified") is not False
            ):
                raise ValueError("invalid omitted evidence")

            context["omitted"].append({
                **ref,
                "reason": "RETRIEVAL_BUDGET"
            })
            continue

        payload = item.get("payload")

        if (
            item.get("status") != "VERIFIED"
            or item.get("integrity_verified") is not True
            or type(payload) is not dict
        ):
            raise ValueError("unverified E36 evidence")

        raw = canonical(payload)

        if (
            hashlib.sha256(raw).hexdigest() != digest
            or type(item.get("total_bytes")) is not int
            or item["total_bytes"] != len(raw)
        ):
            raise ValueError("E36 context integrity failure")

        context["items"].append({
            **ref,
            "payload": payload
        })

    # Include the complete envelope and omission metadata
    # in the actual serialized context budget.
    while len(canonical(context)) > byte_budget:
        if not context["items"]:
            raise ValueError("E36 metadata exceeds budget")

        removed = context["items"].pop()

        context["omitted"].append({
            "evidence_id": removed["evidence_id"],
            "payload_hash": removed["payload_hash"],
            "reason": "GLOBAL_CONTEXT_BUDGET"
        })

    return context
