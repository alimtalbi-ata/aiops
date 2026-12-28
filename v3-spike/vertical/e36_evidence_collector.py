"""Bounded historical Evidence collection for isolated synthetic LAB."""

import math
import re
from time import monotonic

from historical_analyst_critic import assess
from evidence_context_adapter import retrieve_verified_evidence
from e36_historical_binding import bind_historical_evidence
from e36_context_budget import canonical
from enterprise_context import digest


def collect(
    history,
    port,
    token,
    *,
    download_budget=32768,
    context_budget=32768,
    deadline_seconds=30,
    retrieved_sink=None
):
    if (
        type(download_budget) is not int
        or not 1 <= download_budget <= 65536
        or type(context_budget) is not int
        or not 1 <= context_budget <= 65536
        or type(deadline_seconds) is not int
        or not 1 <= deadline_seconds <= 60
    ):
        raise ValueError("invalid E36 collection budget")

    if retrieved_sink is not None and not callable(retrieved_sink):
        raise ValueError("invalid E36 internal sink")

    deadline = monotonic() + deadline_seconds
    baseline = assess(history)["analyst"]

    if baseline["candidates_truncated"]:
        raise ValueError("partial historical correlation")

    refs = {}

    for hypothesis in baseline["hypotheses"]:
        for ref in (
            hypothesis["dependency_evidence"]
            + hypothesis["dependent_evidence"]
        ):
            rid = ref["run_id"]
            eid = ref["evidence_id"]
            sha = ref["payload_hash"]

            if (
                not re.fullmatch(r"RUN-[A-F0-9]{16}", rid)
                or not re.fullmatch(r"EVD-[A-F0-9]{16}", eid)
                or not re.fullmatch(r"[a-f0-9]{64}", sha)
            ):
                raise ValueError("invalid historical identity")

            key = (rid, eid)

            if key in refs and refs[key] != sha:
                raise ValueError("ambiguous historical hash")

            refs[key] = sha

    if len(refs) > 20:
        raise ValueError("E36 collection reference limit")

    remaining = download_budget
    retrieved = []
    skipped = []

    for (rid, eid), sha in sorted(refs.items()):
        seconds = math.floor(deadline - monotonic())

        if remaining <= 0 or seconds < 1:
            skipped.append({
                "run_id": rid,
                "evidence_id": eid,
                "reason": (
                    "DOWNLOAD_BUDGET"
                    if remaining <= 0
                    else "COLLECTION_DEADLINE"
                )
            })
            continue

        result = retrieve_verified_evidence(
            port,
            token,
            rid,
            eid,
            sha,
            byte_budget=remaining,
            deadline_seconds=seconds
        )

        if monotonic() >= deadline:
            raise ValueError("E36 collection deadline exceeded")

        if result["status"] == "VERIFIED":
            size = len(canonical(result["payload"]))

            if size > remaining:
                raise ValueError("E36 collection budget exceeded")

            remaining -= size

        elif result["status"] == "BUDGET_EXCEEDED":
            # The first page may already have consumed bandwidth.
            # Stop further downloads conservatively.
            remaining = 0

        else:
            raise ValueError("invalid E36 collection status")

        retrieved.append(result)

    binding = bind_historical_evidence(
        history,
        retrieved,
        byte_budget=context_budget
    )

    receipt = {
        "classification": "SYNTHETIC_E36_COLLECTION",
        "correlation_sha256": baseline["correlation_sha256"],
        "binding_sha256": binding["binding_sha256"],
        "reference_count": len(refs),
        "retrieved_count": len(retrieved),
        "verified_payload_bytes": sum(
            len(canonical(item["payload"]))
            for item in retrieved
            if item["status"] == "VERIFIED"
        ),
        "download_budget": download_budget,
        "remaining_budget": remaining,
        "skipped": skipped,
        "operational_decision": "DENY",
        "production_authorized": False
    }

    # Internal handoff only, after complete binding validation.
    if retrieved_sink is not None:
        from copy import deepcopy
        retrieved_sink(deepcopy(retrieved))

    return {
        "binding": binding,
        "receipt": receipt,
        "receipt_sha256": digest(receipt)
    }
