"""Compare two local CI receipts; this does not authenticate their provenance."""
import re
from evidence_retrieval import index_references


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_binding(gamma, n8n, *, receiver_sha, receiver_daemon):
    """Call only with receipts created by an exact isolated installed run."""
    _require(isinstance(receiver_sha, str) and re.fullmatch(r"[a-f0-9]{40}", receiver_sha),
             "invalid checkout identity")
    _require(isinstance(receiver_daemon, str) and re.fullmatch(
        r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", receiver_daemon),
             "invalid receiver identity")
    for receipt, classification in (
        (gamma, "V3_INSTALLED_GAMMA_SYNTHETIC_READBACK"),
        (n8n, "V3_INSTALLED_N8N_CANONICAL_ADMISSION"),
    ):
        _require(isinstance(receipt, dict) and receipt.get("classification") == classification
                 and receipt.get("result") == "PASS", "wrong receipt scope")
        _require(receipt.get("receiver_sha") == receiver_sha
                 and receipt.get("receiver_daemon") == receiver_daemon, "foreign receiver")
        _require(receipt.get("execution_submitted") is False
                 and receipt.get("production_authorized") is False, "non-observational receipt")
    _require(gamma.get("postgres_verified") is True
             and n8n.get("native_cli_exit_success") is True
             and n8n.get("replay_denied") is True, "missing installed runtime proof")
    run, incident = gamma.get("run_id"), gamma.get("incident_id")
    _require(isinstance(run, str) and re.fullmatch(r"RUN-[A-F0-9]{16}", run)
             and isinstance(incident, str) and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", incident)
             and n8n.get("run_id") == run and n8n.get("incident_id") == incident, "incident mismatch")
    indexed = index_references(n8n.get("evidence"))
    observed = {eid: item["payload_hash"] for eid, item in indexed.items()}
    _require(len(observed) == 2 and gamma.get("evidence") == observed, "evidence mismatch")
    return {"classification": "V3_INSTALLED_N8N_GAMMA_POSTGRES_BINDING",
            "result": "PASS", "receiver_sha": receiver_sha, "receiver_daemon": receiver_daemon,
            "run_id": run, "incident_id": incident, "evidence": observed,
            "execution_submitted": False, "production_authorized": False}
