"""Offline SRE advisory candidate; not registered in historical RAG or runtime."""
from enterprise_context import EXPANDED_ROOTS, digest

SOURCE = "https://github.com/alimtalbi-ata/sre-agent-skills"
SCOPES = frozenset(("NODE-CI-ENT-K8S-PAR", "NODE-CI-ENT-POD-PAY"))
TEXT = ("Compare container termination status, restart history and current events. "
        "Distinguish resource exhaustion, configuration errors and dependency failures. "
        "Missing observations remain unknown. No operational action is authorized.")

def candidate(resource):
    if not isinstance(resource, str) or resource not in SCOPES or resource not in EXPANDED_ROOTS:
        raise ValueError("unsupported SRE scope")
    record = {"id": "SRE-K8S-TRIAGE-001", "version": 1, "scope": [resource],
              "title": "Kubernetes pod crash triage", "text": TEXT,
              "source": SOURCE, "source_skill": "k8s-pod-crash-triage",
              "classification": "UNAPPROVED_SYNTHETIC_REFERENCE_CANDIDATE",
              "observed_evidence": False, "action_authorized": False,
              "production_authorized": False, "operational_decision": "DENY"}
    return {**record, "sha256": digest(record)}
