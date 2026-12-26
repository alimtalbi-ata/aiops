"""Read-only incident candidate derived from a verified E17 ONTAP dossier.

This adapter NEVER admits an incident into Core. It yields a deterministic,
synthetic candidate for a future authenticated Core correlation integration.
"""
import hashlib
import json
import re


def incident_candidate(dossier, *, scope):
    """Accept only the E17 server-owned scope, never browser-supplied IDs."""
    from portal.e17_read_scope import ReadScope
    if type(scope) is not ReadScope:
        raise ValueError("authoritative E17 scope required")
    for key in ("tenant", "run_id", "incident_id", "context_sha256"):
        value = getattr(scope, key, None)
        if type(value) is not str or not value.strip():
            raise ValueError("incomplete E17 scope")
    if type(dossier) is not dict or dossier.get("synthetic_ui_fixture") is not True:
        raise ValueError("verified synthetic E17 dossier required")
    if dossier.get("production_authorized") is not False:
        raise ValueError("production admission is not authorized by Demo")
    incident = dossier.get("incident_id")
    presentation = dossier.get("presentation")
    if type(incident) is not str or not incident.strip() or type(presentation) is not dict:
        raise ValueError("missing incident binding")
    if incident != scope.incident_id:
        raise ValueError("foreign incident binding")
    if presentation.get("tenant_id") != scope.tenant or presentation.get("core_run_id") != scope.run_id:
        raise ValueError("foreign Evidence scope")
    observations = presentation.get("observations")
    if type(observations) is not list or len(observations) != 3:
        raise ValueError("complete three-phase Evidence required")
    ids = []
    revisions = []
    for item in observations:
        if type(item) is not dict:
            raise ValueError("invalid observation")
        eid, revision = item.get("evidence_id"), item.get("revision")
        if type(eid) is not str or re.fullmatch(r"EVD-[A-F0-9]{16}", eid) is None:
            raise ValueError("server Evidence identity required")
        if type(revision) is not int:
            raise ValueError("revision required")
        ids.append(eid)
        revisions.append(revision)
    if len(set(ids)) != 3 or revisions != sorted(set(revisions)):
        raise ValueError("duplicate or unordered Evidence")
    # Identity is stable on replay of the same authenticated dossier, and
    # changes if the authoritative Evidence binding changes.
    canonical = json.dumps([scope.tenant, scope.run_id, scope.context_sha256, incident, ids, revisions], separators=(",", ":"), ensure_ascii=False)
    fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {
        "schema": "aiops.demo.ontap-incident-candidate.v1",
        "incident_id": incident,
        "tenant_id": scope.tenant,
        "core_run_id": scope.run_id,
        "evidence_ids": ids,
        "fingerprint": fingerprint,
        "classification": "SYNTHETIC_LAB_READ_ONLY",
        "core_admitted": False,
        "diagnosis_executed": False,
        "remediation_executed": False,
    }
