"""Bounded diagnostics for a failed disposable LAB episode (no retry)."""


def failure_details(exc, http_error_type):
    details = {"result": "REFUSED_OR_FAILED", "error_type": type(exc).__name__}
    if isinstance(exc, http_error_type):
        status = exc.status
        if type(status) is int and 100 <= status <= 599:
            details["http_status"] = status
    return details


def invocation_statuses(invocations):
    """Export only bounded status labels, in original invocation order."""
    allowed = ("VALIDATED", "FAILED", "REJECTED", "INVALID", "TIMEOUT", "RECEIVED", "UNAVAILABLE_OR_INVALID")
    return [i["status"] if i["status"] in allowed else "OTHER" for i in invocations]
