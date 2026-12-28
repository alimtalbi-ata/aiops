"""Private E36 bridge for the existing advisory runtime."""

from e36_evidence_collector import collect
from e36_historical_binding import bind_historical_evidence
from enterprise_context import digest


def collect_for_rag(history, port, token):

    captured = []

    collection = collect(
        history,
        port,
        token,
        download_budget=32768,
        context_budget=32768,
        deadline_seconds=30,
        retrieved_sink=captured.append
    )

    if len(captured) != 1:
        raise ValueError("invalid E36 internal handoff")

    receipt = collection["receipt"]

    if (
        digest(receipt) != collection["receipt_sha256"]
        or receipt["classification"] != "SYNTHETIC_E36_COLLECTION"
        or receipt["production_authorized"] is not False
        or receipt["operational_decision"] != "DENY"
    ):
        raise ValueError("invalid E36 collection receipt")

    retrieved = captured[0]

    binding = bind_historical_evidence(
        history,
        retrieved,
        byte_budget=32768
    )

    if (
        binding != collection["binding"]
        or binding["binding_sha256"] != receipt["binding_sha256"]
        or binding["correlation_sha256"] != receipt["correlation_sha256"]
        or len(retrieved) != receipt["retrieved_count"]
    ):
        raise ValueError("unbound E36 collection")

    # Private input for execute_rag, never an HTTP response.
    return retrieved
