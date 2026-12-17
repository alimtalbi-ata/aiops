"""One-shot internal E17 submission contract; not an authorization boundary.

Caller must own the live LAB target and perform scoped HITL checks. The Worker
and target retain all existing policy, reservation and replay enforcement.
An ambiguous response must be reconciled via independent readback, not retried.
"""
import re


def submit_once(post, run_id, approval):
    """Use a trusted internal transport, never browser-provided destinations.

    Return only a bounded submission state, never a recovery verdict. The caller
    must persist/serialize attempts before invoking; this helper does not fence
    concurrent or subsequent invocations, nor reserve or execute a target itself.
    """
    if (type(run_id) is not str or not re.fullmatch(r"RUN-[A-F0-9]{16}", run_id)
            or type(approval) is not dict or set(approval) != {"receipt_id", "receipt_sha256"}
            or type(approval["receipt_id"]) is not str
            or not re.fullmatch(r"HITL-[a-f0-9]{32}", approval["receipt_id"])
            or type(approval["receipt_sha256"]) is not str
            or not re.fullmatch(r"[a-f0-9]{64}", approval["receipt_sha256"])):
        raise ValueError("invalid internal E17 submission binding")
    expected = {"classification": "V3_E17_PRODUCT_WORKER_SUBMITTED",
                "workflow_id": run_id, "run_id": run_id, "executor": "temporal",
                "production_authorized": False}
    state = "UNKNOWN"
    try:
        status, response = post("worker", 815, "/api/v3/lab/e17/start/" + run_id, dict(approval))
        if (type(status) is int and status == 200 and type(response) is dict
                and response.keys() == expected.keys()
                and response["production_authorized"] is False
                and response == expected):
            state = "SUBMITTED"
    except Exception:
        # Never disclose upstream data, and never retry after an uncertain send.
        pass
    return {"classification": "SYNTHETIC_E17_SUBMISSION_STATE", "run_id": run_id,
            "state": state, "verification": "UNKNOWN", "operational_decision": "DENY",
            "production_authorized": False, "automatic_retry": False}
