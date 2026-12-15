"""Private native E32 cache receipt acquisition, never an archive importer.

The server composition root must authenticate the live completion source and
independently pin installation, source and Temporal execution. No default
source or route is registered here. The owner directory is trusted private
state on that same LAB; this module does not establish tenant ACLs.
"""
from copy import deepcopy
from pathlib import Path

from core.v3_e32_run_source import CanonicalRun
from core.v3_e32_select import ReceiptSet, Snapshot
from dependency_cache_canonical_snapshot import FILENAME
from dependency_cache_canonical_readback import reread_private_snapshot
from dependency_cache_durable_readback import DB, durable_owner_readback
from dependency_cache_receipt_join import join
from dependency_component_archive import require
from worker.v3_autonomous_contract import match

_UUID = r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"


def native_cache_provider(*, installation_id, source_sha, temporal_run_id,
                          owner_directory, read_live_completion, env, expected_verdict):
    """Build the existing Core callback from fixed, server-owned inputs.

    read_live_completion(run_id, temporal_run_id) returns exactly one
    authenticated live (owner, driver) pair. It must not read an uploaded
    dossier, invoke an action or infer a new outcome.
    """
    require(match(installation_id, _UUID) and match(temporal_run_id, _UUID)
            and match(source_sha, r"[a-f0-9]{40}")
            and callable(read_live_completion)
            and expected_verdict in ("RECOVERED", "NOT_RECOVERED"), "missing native server context")
    directory = Path(owner_directory)
    require(directory.is_absolute() and directory.resolve() == directory,
            "private owner directory required")
    reader_env = dict(env)

    def acquire(run, **pins):
        require(type(run) is CanonicalRun and pins == {
            "installation_id": installation_id, "source_sha": source_sha,
            "temporal_run_id": temporal_run_id},
            "foreign native job context")
        require(run.incident_id == "INC-CI-INGEST-" + run.batch_sha256[:32],
                "foreign canonical batch")
        pair = read_live_completion(run.run_id, temporal_run_id)
        require(type(pair) is tuple and len(pair) == 2
                and all(type(part) is dict for part in pair),
                "missing or ambiguous live completion")
        owner, driver = deepcopy(pair)
        history = driver.get("temporal_history")
        require(type(history) is dict and history.get("temporal_run_id") == temporal_run_id,
                "foreign native Temporal history")
        require(owner.get("recipe_expected_verdict") == expected_verdict, "foreign owner recipe")
        joined = join(owner, driver, source_sha, expected_verdict)
        if expected_verdict == "NOT_RECOVERED":
            require(joined["probe_successes"] == {"baseline":5,"incident":0,"after":0},
                    "negative recipe requires complete measured unavailability")
        require(joined["run_id"] == run.run_id and joined["incident_id"] == run.incident_id
                and joined.get("temporal_run_id") == temporal_run_id, "foreign joined outcome")
        durable = durable_owner_readback(joined, directory / DB, source_sha,
                                       expected_temporal_run_id=temporal_run_id)
        canonical = reread_private_snapshot(joined, directory / FILENAME, source_sha,
            reader_env, expected_batch_sha256=run.batch_sha256)
        require(durable.get("temporal_run_id") == temporal_run_id
                and canonical.get("canonical_batch_sha256") == run.batch_sha256,
                "missing native readback")
        return Snapshot(installation_id, run.run_fields(), run.incident_id,
            "v3-synthetic-ingestion", True, run.incident_payload(),
            (ReceiptSet(joined, canonical, durable),))

    return acquire


def reconcile_completed_cache(run_id, incident_id, *, installation_id, source_sha,
                              temporal_run_id, owner_directory, read_job_completion,
                              env, connect_temporal, expected_verdict=None, confirm_runtime=None):
    """Private LAB job entrypoint: re-read exact completed Temporal execution.

    The caller must attest the installation, supply an async client factory bound to its
    private Temporal service, and supply the original completion from this
    live job (not an archive). The mandatory confirm_runtime callback must obtain
    a fresh trusted host observation after all receipts are acquired and before
    Core writes. It must not be a constant or derived from receipt data.
    Call in a synchronous private job process.
    No workflow submission, action retry, public route or default provider.
    """
    import asyncio
    from core.v3_e32_native_reconcile import reconcile_native
    from dependency_cache_temporal_readback import read_completed_temporal
    from dependency_component_archive import digest

    require(callable(confirm_runtime), "E32 trusted runtime confirmation unavailable")
    require(expected_verdict in ("RECOVERED", "NOT_RECOVERED"), "missing fixed recipe verdict")
    require(callable(read_job_completion) and callable(connect_temporal),
            "missing authenticated live completion source")

    def read_live_completion(rid, pin):
        pair = read_job_completion(rid, pin)
        require(type(pair) is tuple and len(pair) == 2
                and all(type(part) is dict for part in pair),
                "missing or ambiguous job completion")
        owner, driver = deepcopy(pair)
        history = driver.get("temporal_history")
        require(type(history) is dict and history.get("temporal_run_id") == pin
                and driver.get("run_id") == rid
                and driver.get("incident_id") == incident_id
                and driver.get("source_sha") == source_sha
                and match(driver.get("action_sha256"), r"[a-f0-9]{64}"),
                "foreign job completion")
        # Never submit or resolve a workflow ID to its latest execution.
        async def reread():
            client = await asyncio.wait_for(connect_temporal(), timeout=10)
            return await read_completed_temporal(client, rid, pin, driver["action_sha256"])
        action, observed = asyncio.run(reread())
        require(digest(action) == driver["action_sha256"] and observed == history,
                "live Temporal completion differs from job receipt")
        return owner, {**driver, "temporal_history": observed}

    provider = native_cache_provider(
        installation_id=installation_id, source_sha=source_sha,
        temporal_run_id=temporal_run_id, owner_directory=owner_directory,
        read_live_completion=read_live_completion, env=env, expected_verdict=expected_verdict)
    return reconcile_native(run_id, incident_id, installation_id=installation_id,
        source_sha=source_sha, temporal_run_id=temporal_run_id,
        acquire_snapshot=provider, confirm_runtime=confirm_runtime)
