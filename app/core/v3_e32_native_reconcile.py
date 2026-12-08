"""Private E32 composition: canonical Run -> trusted receipt acquisition -> Core CAS.

No HTTP route, default provider, archive import, action or retry. The caller
must own the installation context and authenticate its live receipt provider.
This module is not a tenant ACL or an installation attestation.
"""
from core.v3_e32_reconcile import matches, require
from core.v3_e32_run_source import read_canonical_run
from core.v3_e32_select import Snapshot, select_reconciliation

_UUID = r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"


def reconcile_native(run_id, incident_id, *, installation_id, source_sha,
                     temporal_run_id, acquire_snapshot=None, confirm_runtime=None):
    """One reconciliation of a live cache LAB job, never replay the action.

    Pins originate in the authenticated server job context. The supplied
    provider must independently acquire joined, canonical and durable owner
    receipts for that context. Its output is never accepted from a client.
    """
    require(callable(acquire_snapshot), "E32 live receipt provider unavailable")
    require(callable(confirm_runtime), "E32 trusted runtime confirmation unavailable")
    require(matches(installation_id, _UUID) and matches(temporal_run_id, _UUID)
            and matches(source_sha, r"[a-f0-9]{40}"), "invalid native job pins")
    run = read_canonical_run(run_id, incident_id)

    def read_snapshot(rid):
        snapshot = acquire_snapshot(run, installation_id=installation_id,
                                    source_sha=source_sha,
                                    temporal_run_id=temporal_run_id)
        require(type(snapshot) is Snapshot and rid == run.run_id
                and snapshot.run == run.run_fields()
                and snapshot.incident_id == run.incident_id
                and snapshot.incident_payload == run.incident_payload(),
                "live snapshot differs from canonical Core Run")
        return snapshot

    selected, receipts = select_reconciliation(
        run_id, installation_id=installation_id, source_sha=source_sha,
        read_snapshot=read_snapshot)
    require(selected["canonical_batch_sha256"] == run.batch_sha256
            and receipts.canonical.get("canonical_batch_sha256") == run.batch_sha256
            and receipts.joined.get("temporal_run_id") == temporal_run_id
            and receipts.owner.get("temporal_run_id") == temporal_run_id,
            "native receipt binding missing or foreign")
    # The existing writer rechecks the batch/version under the database lock.
    # No automatic retry: a new job must not be inferred from a failed response.
    from core.main import persist_e32_reconciliation
    # The trusted coordinator must compare a fresh runtime observation with
    # its independently pinned initial identity AFTER receipt acquisition.
    # A missing, false, malformed or failed confirmation must not enter the
    # writer. No Docker access or runtime authority is added to Core.
    require(confirm_runtime(run, installation_id=installation_id,
                            source_sha=source_sha,
                            temporal_run_id=temporal_run_id) is True,
            "E32 runtime identity no longer confirmed")
    return persist_e32_reconciliation(run_id, run.version, receipts.joined,
        receipts.canonical, receipts.owner, expected_batch_sha256=run.batch_sha256,
        expected_temporal_run_id=temporal_run_id)
