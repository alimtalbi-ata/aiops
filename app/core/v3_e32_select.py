"""Offline Core-side selection contract for already acquired E32 LAB receipts.

No runtime provider is registered here. A privileged server composition root
must supply a read-only, authenticated provider and pin the installation and
source independently of the snapshot. This is not a deserialization boundary.
"""
from copy import deepcopy
from dataclasses import dataclass

from core.v3_e32_reconcile import matches, plan, require


@dataclass(frozen=True)
class ReceiptSet:
    joined: dict
    canonical: dict
    owner: dict


@dataclass(frozen=True)
class Snapshot:
    installation_id: str
    run: dict
    incident_id: str
    incident_source: str
    synthetic: bool
    incident_payload: dict
    candidates: tuple[ReceiptSet, ...]


def canonical_batch(source, synthetic, payload):
    """Check the existing scope-less LAB ingestion lineage, not tenant ACL."""
    require(source == "v3-synthetic-ingestion" and synthetic is True,
            "not a canonical E32 source")
    require(type(payload) is dict and set(payload) == {"classification", "batch_sha256"}
            and payload["classification"] == "SYNTHETIC_INGESTION"
            and matches(payload["batch_sha256"], r"[a-f0-9]{64}"), "unqualified E32 LAB scope")
    return payload["batch_sha256"]


def select_reconciliation(run_id, *, installation_id, source_sha, read_snapshot=None):
    """Select exactly one coherent outcome, never write, execute or retry.

    The provider must acquire the Run/incident and all receipts from this live
    installation, not an uploaded dossier or archive. The caller must establish
    that provenance and recheck canonical scope and version atomically before
    invoking the persistence path. A missing provider means disabled.
    """
    require(callable(read_snapshot), "E32 receipt source unavailable")
    require(matches(run_id, r"RUN-[A-F0-9]{16}")
            and matches(installation_id, r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
            and matches(source_sha, r"[a-f0-9]{40}"), "invalid pinned E32 identity")
    snapshot = read_snapshot(run_id)
    require(type(snapshot) is Snapshot and snapshot.installation_id == installation_id,
            "foreign or missing E32 installation")
    require(type(snapshot.candidates) is tuple and len(snapshot.candidates) == 1
            and type(snapshot.candidates[0]) is ReceiptSet, "missing or ambiguous E32 receipts")
    run, payload, receipts = deepcopy((snapshot.run, snapshot.incident_payload, snapshot.candidates[0]))
    require(type(run) is dict and run.get("run_id") == run_id
            and run.get("incident_id") == snapshot.incident_id,
            "not a canonical E32 source")
    batch = canonical_batch(snapshot.incident_source, snapshot.synthetic, payload)
    parts = (receipts.joined, receipts.canonical, receipts.owner)
    require(all(type(p) is dict and p.get("source_sha") == source_sha for p in parts),
            "foreign E32 receipt source")
    return {**plan(run, *parts), "canonical_batch_sha256": batch}, receipts
