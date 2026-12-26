"""Read-only incident candidate derived from a verified E17 ONTAP dossier.

This adapter NEVER admits an incident into Core. It yields a deterministic,
synthetic candidate for a future authenticated Core correlation integration.
"""
import hashlib
import json


def incident_candidate(dossier):
    if type(dossier) is not dict or dossier.get("synthetic_ui_fixture") is not True:
        raise ValueError("verified synthetic E17 dossier required")
    if dossier.get("production_authorized") is not False:
        raise ValueError("production admission is not authorized by Demo")
    incident = dossier.get("incident_id")
    presentation = dossier.get("presentation")
    if type(incident) is not str or not incident.strip() or type(presentation) is not dict:
        raise ValueError("missing incident binding")
    observations = presentation.get("observations")
    if type(observations) is not list or len(observations) != 3:
        raise ValueError("complete three-phase Evidence required")
    ids = []
    revisions = []
    for item in observations:
        if type(item) is not dict:
            raise ValueError("invalid observation")
        eid, revision = item.get("evidence_id"), item.get("revision")
        if type(eid) is not str or not eid.startswith("EVD-") or len(eid) != 20:
            raise ValueError("server Evidence identity required")
        if type(revision) is not int:
            raise ValueError("revision required")
        ids.append(eid)
        revisions.append(revision)
    if len(set(ids)) != 3 or revisions != sorted(set(revisions)):
        raise ValueError("duplicate or unordered Evidence")
    # Identity is stable on replay of the same authenticated dossier, and
    # changes if the authoritative Evidence binding changes.
    canonical = json.dumps([incident, ids, revisions], separators=(",", ":"), ensure_ascii=False)
    fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {
        "schema": "aiops.demo.ontap-incident-candidate.v1",
        "incident_id": incident,
        "evidence_ids": ids,
        "fingerprint": fingerprint,
        "classification": "SYNTHETIC_LAB_READ_ONLY",
        "core_admitted": False,
        "diagnosis_executed": False,
        "remediation_executed": False,
    }
