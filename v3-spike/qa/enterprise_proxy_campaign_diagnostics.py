"""Bounded diagnostics for a failed disposable LAB episode (no retry)."""


def failure_details(exc, http_error_type):
    details = {"result": "REFUSED_OR_FAILED", "error_type": type(exc).__name__}
    if isinstance(exc, http_error_type):
        status = exc.status
        if type(status) is int and 100 <= status <= 599:
            details["http_status"] = status
    if type(exc).__name__ == "WorkflowFailureError":
        allowed = ("WorkflowFailureError", "ActivityError", "ApplicationError",
                   "TimeoutError", "CancelledError", "TerminatedError",
                   "ServerError", "ChildWorkflowError")
        chain = []
        seen = set()
        current = exc
        while isinstance(current, BaseException) and id(current) not in seen and len(chain) < 8:
            seen.add(id(current))
            name = type(current).__name__
            item = {"type": name if name in allowed else "OTHER"}
            if isinstance(current, http_error_type):
                status = current.status
                if type(status) is int and 100 <= status <= 599:
                    item["http_status"] = status
            chain.append(item)
            current = getattr(current, "cause", None) or current.__cause__
        details["temporal_failure_chain"] = chain
    return details


def invocation_statuses(invocations):
    """Export only bounded status labels, in original invocation order."""
    allowed = ("VALIDATED", "FAILED", "REJECTED", "INVALID", "TIMEOUT", "RECEIVED", "UNAVAILABLE_OR_INVALID")
    return [i["status"] if i["status"] in allowed else "OTHER" for i in invocations]


def invocation_rejection_codes(invocations):
    """Preserve invocation order without exporting arbitrary rejection text."""
    allowed = (
        "TRANSPORT_OR_ENVELOPE_INVALID", "SCHEMA_FIELDS_INVALID",
        "ABSTAIN_WITH_SELECTION", "CANDIDATE_OR_CITATION_TYPE_INVALID",
        "CITATION_SET_MISMATCH", "ANALYST_VERDICT_INVALID",
        "CRITIC_SELECTION_OR_VERDICT_INVALID",
    )
    return [None if i.get("rejection_code") is None else
            i["rejection_code"] if i["rejection_code"] in allowed else "OTHER"
            for i in invocations]
