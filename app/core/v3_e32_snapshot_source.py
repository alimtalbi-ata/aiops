"""Glue for trusted E32 producer-side readers, disabled without wiring.

Attestation and receipt acquisition are application-owned, authenticated
capabilities, not JSON parsers. This module never establishes that trust,
opens the owner database, creates a route, grants an action or writes to Core.
"""
from copy import deepcopy
from dataclasses import dataclass

from core.v3_e32_reconcile import matches, require
from core.v3_e32_run_source import CanonicalRun, read_canonical_run
from core.v3_e32_select import ReceiptSet, Snapshot

_UUID = r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"
_RUN = r"RUN-[A-F0-9]{16}"
_INC = r"INC-CI-INGEST-[a-f0-9]{32}"


@dataclass(frozen=True)
class Installation:
    daemon_id: str
    source_sha: str


@dataclass(frozen=True)
class ProducerReadback:
    installation: Installation
    run_id: str
    incident_id: str
    batch_sha256: str
    candidates: tuple[ReceiptSet, ...]


def bind_snapshot_source(*, installation, run_id, incident_id,
                         attest=None, acquire=None):
    """Bind the existing selector to one private, authenticated LAB job.

    Pins are independently known to the calling server. The attest callable
    must read actual installed identity; acquire must read authoritative
    producers in that installation, including the passed canonical batch.
    Runtime wiring absent or unqualified: do not register this callback.
    """
    require(type(installation) is Installation
            and matches(installation.daemon_id, _UUID)
            and matches(installation.source_sha, r"[a-f0-9]{40}")
            and matches(run_id, _RUN) and matches(incident_id, _INC),
            "invalid E32 job identity")
    require(callable(attest) and callable(acquire), "native E32 reader unavailable")

    def snapshot(requested_run):
        require(type(requested_run) is str and requested_run == run_id,
                "foreign E32 job")
        pinned = attest()
        require(type(pinned) is Installation and pinned == installation,
                "foreign E32 installation")
        current = read_canonical_run(run_id, incident_id)
        require(type(current) is CanonicalRun and current.run_id == run_id
                and current.incident_id == incident_id
                and matches(current.batch_sha256, r"[a-f0-9]{64}"), "foreign native Run/incident batch")
        result = acquire(current)
        require(type(result) is ProducerReadback and type(result.installation) is Installation
                and result.installation == pinned and result.run_id == run_id
                and result.incident_id == incident_id and result.batch_sha256 == current.batch_sha256,
                "foreign E32 acquisition")
        require(type(result.candidates) is tuple and len(result.candidates) == 1
                and type(result.candidates[0]) is ReceiptSet, "missing or ambiguous E32 receipts")
        receipts = deepcopy(result.candidates)
        # The acquisition envelope can echo the requested batch. Require the
        # Evidence reader itself to have recomputed and returned the same pin.
        evidence = receipts[0].canonical
        require(type(evidence) is dict
                and matches(evidence.get("canonical_batch_sha256"), r"[a-f0-9]{64}")
                and evidence["canonical_batch_sha256"] == current.batch_sha256,
                "missing or foreign E32 Evidence batch proof")
        checked = attest()
        require(type(checked) is Installation and checked == pinned,
                "E32 installation changed during acquisition")
        return Snapshot(pinned.daemon_id, current.run_fields(), incident_id,
                        "v3-synthetic-ingestion", True, current.incident_payload(), receipts)

    return snapshot
