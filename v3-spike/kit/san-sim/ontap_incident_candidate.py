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
    expected_phases = ("BASELINE", "DEGRADED", "RESTORED")
    for item, phase in zip(observations, expected_phases, strict=True):
        if (type(item) is not dict or item.get("phase") != phase
                or item.get("verification") != "SOURCE_BYTES_VERIFIED_ONLY"):
            raise ValueError("unverified observation phase")
        eid, revision = item.get("evidence_id"), item.get("revision")
        if type(eid) is not str or re.fullmatch(r"EVD-[A-F0-9]{16}", eid) is None:
            raise ValueError("server Evidence identity required")
        if type(revision) is not int:
            raise ValueError("revision required")
        ids.append(eid)
        revisions.append(revision)
    if len(set(ids)) != 3 or revisions != [1, 2, 3]:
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


def incident_timeline(candidate, dossier):
    """Render a read-only three-phase incident timeline for GAMMA.

    The caller must pass a candidate computed from the authoritative E17 scope.
    This is presentation data only, not a Core incident or AI diagnosis.
    """
    if (type(candidate) is not dict or candidate.get("schema") != "aiops.demo.ontap-incident-candidate.v1"
            or candidate.get("classification") != "SYNTHETIC_LAB_READ_ONLY"
            or candidate.get("core_admitted") is not False
            or candidate.get("diagnosis_executed") is not False
            or candidate.get("remediation_executed") is not False):
        raise ValueError("read-only incident candidate required")
    if type(dossier) is not dict or dossier.get("synthetic_ui_fixture") is not True:
        raise ValueError("synthetic dossier required")
    if dossier.get("incident_id") != candidate.get("incident_id"):
        raise ValueError("incident mismatch")
    presentation = dossier.get("presentation")
    if (type(presentation) is not dict
            or presentation.get("tenant_id") != candidate.get("tenant_id")
            or presentation.get("core_run_id") != candidate.get("core_run_id")):
        raise ValueError("foreign dossier")
    observations = presentation.get("observations")
    if type(observations) is not list or len(observations) != 3:
        raise ValueError("three verified phases required")
    ids = candidate.get("evidence_ids")
    if (type(ids) is not list or len(ids) != 3
            or any(type(e) is not str or re.fullmatch(r"EVD-[A-F0-9]{16}", e) is None for e in ids)
            or len(set(ids)) != 3):
        raise ValueError("three distinct server Evidence IDs required")
    phases = ("BASELINE", "DEGRADED", "RESTORED")
    timeline = []
    for i, (item, expected) in enumerate(zip(observations, phases, strict=True)):
        if (type(item) is not dict or item.get("phase") != expected
                or item.get("verification") != "SOURCE_BYTES_VERIFIED_ONLY"
                or item.get("evidence_id") != candidate["evidence_ids"][i]
                or type(item.get("revision")) is not int
                or item["revision"] != i + 1):
            raise ValueError("unverified phase binding")
        timeline.append({"phase": expected, "revision": item["revision"],
                         "evidence_id": item["evidence_id"], "source": "SYNTHETIC_LAB"})
    return {"schema": "aiops.demo.ontap-incident-timeline.v1",
            "incident_id": candidate["incident_id"],
            "fingerprint": candidate["fingerprint"],
            "tenant_id": candidate["tenant_id"],
            "core_run_id": candidate["core_run_id"],
            "events": timeline, "core_admitted": False,
            "diagnosis_status": "NOT_EXECUTED", "remediation_status": "NOT_EXECUTED"}


def verify_existing_core_binding(candidate, *, read_run):
    """Independently verify a pre-existing Core Run; never create or admit one.

    Caller supplies the authenticated Core read_run transport. A candidate's
    E17 identity alone is not evidence that Core admitted an incident.
    """
    if (type(candidate) is not dict
            or candidate.get("schema") != "aiops.demo.ontap-incident-candidate.v1"
            or candidate.get("classification") != "SYNTHETIC_LAB_READ_ONLY"
            or candidate.get("core_admitted") is not False
            or candidate.get("diagnosis_executed") is not False
            or candidate.get("remediation_executed") is not False
            or type(candidate.get("fingerprint")) is not str
            or re.fullmatch(r"[a-f0-9]{64}", candidate["fingerprint"]) is None
            or type(candidate.get("core_run_id")) is not str
            or re.fullmatch(r"RUN-[A-F0-9]{16}", candidate["core_run_id"]) is None
            or type(candidate.get("tenant_id")) is not str
            or not candidate["tenant_id"]
            or type(candidate.get("evidence_ids")) is not list
            or len(candidate["evidence_ids"]) != 3
            or len(set(candidate["evidence_ids"])) != 3
            or any(type(e) is not str or re.fullmatch(r"EVD-[A-F0-9]{16}", e) is None for e in candidate["evidence_ids"])
            or type(candidate.get("incident_id")) is not str
            or not candidate["incident_id"]
            or not callable(read_run)):
        raise ValueError("untrusted candidate or Core reader")
    observed = read_run(candidate["core_run_id"])
    if (type(observed) is not dict or type(observed.get("run")) is not dict
            or observed.get("classification") != "SYNTHETIC_CANONICAL_RUN"
            or observed.get("production_authorized") is not False
            or observed["run"].get("run_id") != candidate["core_run_id"]
            or observed["run"].get("incident_id") != candidate["incident_id"]
            or observed["run"].get("mode") != "DEMO"):
        raise ValueError("Core readback does not match E17 identity")
    return {"schema": "aiops.demo.ontap-core-binding-readback.v1",
            "fingerprint": candidate["fingerprint"],
            "core_run_id": candidate["core_run_id"],
            "incident_id": candidate["incident_id"],
            "core_readback_verified": True,
            "tenant_acl_qualified": False,
            "diagnosis_executed": False,
            "remediation_executed": False,
            "production_authorized": False}


def read_existing_core_binding(candidate, core_port, token):
    """Use the existing authenticated loopback Core reader, never a Demo HTTP API."""
    from pathlib import Path
    import sys
    vertical = Path(__file__).resolve().parents[2] / "vertical"
    if not (vertical / "core_read.py").is_file():
        raise ValueError("Enterprise Core reader unavailable")
    sys.path.insert(0, str(vertical))
    from core_read import read_run
    return verify_existing_core_binding(
        candidate, read_run=lambda run_id: read_run(core_port, token, run_id))


def read_authorized_core_binding(dossier, *, scope, core_port, token):
    """E17 server scope is authoritative; never accept browser-crafted candidates."""
    verified_candidate = incident_candidate(dossier, scope=scope)
    return read_existing_core_binding(verified_candidate, core_port, token)


def reconcile_published_core_run(dossier, *, scope, publication, read_run):
    """Compare an independently published canonical Run without conflating E17 IDs.

    The caller must supply a receipt from the existing Core ingestion publisher.
    This is a read-only comparison, not a source-to-Core provenance link,\n    Core admission or tenant ACL proof.
    """
    source = incident_candidate(dossier, scope=scope)
    if not callable(read_run):
        raise ValueError("independent Core reader required")
    if type(publication) is not dict or publication.get("production_authorized") is not False:
        raise ValueError("unqualified Core publication")
    if "source_fingerprint" in publication and publication["source_fingerprint"] != source["fingerprint"]:
        raise ValueError("foreign ONTAP publication")
    if publication.get("stored_evidence") is not None and type(publication["stored_evidence"]) is not list:
        raise ValueError("invalid Core Evidence receipt")
    core = publication.get("core")
    if type(core) is not dict or core.get("classification") != "SYNTHETIC_CANONICAL_RUN":
        raise ValueError("canonical Core readback required")
    if core.get("production_authorized") is not False or core.get("tenant_acl_qualified") is not False:
        raise ValueError("Core readback cannot authorize production or tenant ACL")
    run = core.get("run")
    if (type(run) is not dict or type(run.get("run_id")) is not str
            or re.fullmatch(r"RUN-[A-F0-9]{16}", run["run_id"]) is None
            or type(run.get("incident_id")) is not str
            or re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", run["incident_id"]) is None
            or run.get("mode") != "DEMO"
            or run.get("status") not in ("CREATED", "RUNNING", "WAITING", "BLOCKED", "RESOLVED", "FAILED", "CANCELLED")):
        raise ValueError("invalid canonical Core identity")
    if run["run_id"] == source["core_run_id"] or run["incident_id"] == source["incident_id"]:
        raise ValueError("E17 source identity must not masquerade as a newly published Core Run")
    independent = read_run(run["run_id"])
    if (type(independent) is not dict
            or independent.get("classification") != "SYNTHETIC_CANONICAL_RUN"
            or independent.get("production_authorized") is not False
            or independent.get("tenant_acl_qualified") is not False
            or type(independent.get("run")) is not dict
            or independent["run"] != run):
        raise ValueError("independent Core readback mismatch")
    return {
        "schema": "aiops.demo.ontap-core-publication-map.v1",
        "source_fingerprint": source["fingerprint"],
        "source_tenant_id": source["tenant_id"],
        "source_e17_run_id": source["core_run_id"],
        "source_e17_incident_id": source["incident_id"],
        "source_evidence_ids": list(source["evidence_ids"]),
        "published_core_run_id": run["run_id"],
        "published_core_incident_id": run["incident_id"],
        "published_core_status": run["status"],
        "core_readback_verified": True,
        "source_to_core_provenance_verified": False,
        "source_evidence_attached_to_core": False,
        "tenant_acl_qualified": False,
        "diagnosis_executed": False,
        "remediation_executed": False,
        "production_authorized": False,
    }


def read_published_core_mapping(dossier, *, scope, publication, core_port, token):
    """Use the existing bounded authenticated Core transport for a published Run.

    This adapter performs no Core writes and makes no provenance/tenant ACL claim.
    """
    from pathlib import Path
    import sys
    vertical = Path(__file__).resolve().parents[2] / "vertical"
    if not (vertical / "core_read.py").is_file():
        raise ValueError("Enterprise Core reader unavailable")
    sys.path.insert(0, str(vertical))
    from core_read import read_run
    return reconcile_published_core_run(
        dossier, scope=scope, publication=publication,
        read_run=lambda run_id: read_run(core_port, token, run_id))
