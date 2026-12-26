"""Bounded receiver failure summary; no runtime dependencies."""

def failure_summary(doc):
    # Export only bounded status and failure types, not raw model prompts or tokens.
    summary = {k:doc.get(k) for k in ("source_sha","campaign_profile","classification","result",
        "completed","runs","evidence","validated_model_calls","worker_receipts","temporal_histories")}
    summary["cases"] = [{k:c.get(k) for k in ("incident_type","phase","result","error_type","http_status")}
                        for c in doc["cases"]]
    for row, case in zip(summary["cases"], doc["cases"]):
        expected = case.get("expected")
        if type(expected) is str and expected in ("RECOVERED", "NOT_RECOVERED"):
            row["expected"] = expected
        diagnostics = case.get("admission_diagnostics", {})
        if isinstance(diagnostics, dict):
            row["admission_diagnostics"] = {
                k: diagnostics[k] for k in ("observation_supported", "expected_model_order", "lease_remaining")
                if type(diagnostics.get(k)) is bool}
            row["admission_diagnostics"].update({
                k: diagnostics[k] for k in ("invocation_count", "validated_count")
                if type(diagnostics.get(k)) is int and 0 <= diagnostics[k] <= 2})
            # Existing signed report receipts already contain measured latency.
            # Export integer milliseconds only, never provider payloads.
            review = case.get("review")
            assessment = review.get("assessment") if type(review) is dict else None
            invocations = assessment.get("invocations") if type(assessment) is dict else None
            if type(invocations) is list and len(invocations) <= 2 and all(
                    type(i) is dict and type(i.get("latency_ms")) in (int, float)
                    and 0 <= i["latency_ms"] <= 120000 for i in invocations):
                row["admission_diagnostics"]["invocation_latency_ms"] = [
                    round(i["latency_ms"]) for i in invocations]
            # Keep the E33_V4 ledger order. Missing counters never mean zero retries.
            if type(invocations) is list and 1 <= len(invocations) <= 2 and all(
                    type(i) is dict and i.get("role") == role and i.get("prompt_version") == "E33_V4"
                    and type(i.get("request_count")) is int and type(i.get("retry_count")) is int
                    and (i["request_count"], i["retry_count"]) in ((1, 0), (2, 1))
                    for role, i in zip(("ANALYST", "CRITIC"), invocations)):
                row["admission_diagnostics"]["invocation_attempts"] = [
                    {k: i[k] for k in ("role", "request_count", "retry_count")} for i in invocations]
            statuses = diagnostics.get("invocation_statuses")
            if type(statuses) is list and len(statuses) <= 2 and all(
                    type(status) is str and status in ("VALIDATED", "FAILED", "REJECTED",
                        "INVALID", "TIMEOUT", "OTHER", "RECEIVED", "UNAVAILABLE_OR_INVALID") for status in statuses):
                row["admission_diagnostics"]["invocation_statuses"] = statuses
            codes = diagnostics.get("invocation_rejection_codes")
            if type(codes) is list and len(codes) <= 2 and all(
                    code is None or (type(code) is str and code in (
                        "TRANSPORT_OR_ENVELOPE_INVALID", "SCHEMA_FIELDS_INVALID",
                        "ABSTAIN_WITH_SELECTION", "CANDIDATE_OR_CITATION_TYPE_INVALID",
                        "CITATION_SET_MISMATCH", "ANALYST_VERDICT_INVALID",
                        "CRITIC_SELECTION_OR_VERDICT_INVALID", "OTHER")) for code in codes):
                row["admission_diagnostics"]["invocation_rejection_codes"] = codes
            for key, allowed in (("assessment_state", ("OBSERVATION_SUPPORTED", "DISPUTED", "UNKNOWN")),
                                 ("critic_verdict", ("AGREE_CANDIDATE", "CHALLENGE_CANDIDATE", "ABSTAIN"))):
                value = diagnostics.get(key)
                if type(value) is str and value in allowed:
                    row["admission_diagnostics"][key] = value
    summary["production_authorized"] = False
    return summary
