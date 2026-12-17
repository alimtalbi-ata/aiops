"""Hosted disposable E34 connector; not a route or independently executable entrypoint."""
import os

from core.v3_novashop_s3_reconcile import _record_closure
from novashop_s3_admission import require
from novashop_s3_closure_acquire import _acquire_live
from novashop_s3_lab_db_peer import confirm_peer
from shared.novashop_s3_contract import digest


def _reconcile_original(conn, boot_peer, confirm_source, **trusted):
    """Connect same-process owner readers to the existing private transaction.

    The recipe must bootstrap the peer via docker exec and own the connection.
    confirm_source must reread the Core/Evidence/PG composition identifiers and
    mounts, not the contents of a caller-supplied receipt.
    """
    require(os.getenv("NOVASHOP_E34_CLOSURE_READBACK")=="1"
            and os.getenv("GITHUB_ACTIONS")=="true"
            and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and conn.autocommit is True and callable(confirm_source))

    def admit(candidate):
        require(candidate is conn)
        confirm_peer(candidate,boot_peer)
        return True

    admit(conn)
    def source_digest():
        source=confirm_source()
        require(type(source) is dict and bool(source))
        return digest(source)

    source_sha=source_digest()
    acquisition=_acquire_live(**trusted)
    run_id=acquisition.report["run_id"]
    runtime=acquisition.report["runtime_sha256"]
    boot=(boot_peer.system_identifier,boot_peer.database_oid,boot_peer.database_name,boot_peer.session_role)

    def pin(runtime_sha, source_digest):
        return digest({"oci_runtime":runtime_sha,"source_runtime":source_digest,"db_peer":boot})

    def reload_runtime():
        return pin(acquisition.confirm_runtime(),source_digest())

    row=conn.execute(
        "SELECT status,version FROM aiops.runs WHERE run_id=%s AND incident_id=%s",
        (run_id,acquisition.report["incident_id"])).fetchone()
    require(row is not None and row[0]=="CREATED" and type(row[1]) is int and 1<=row[1]<2**31-2)
    def read_transaction_receipts():
        original, policy, effect, history, verify=acquisition.read_owner()
        require(digest(original["evidence"])==acquisition.report["evidence_sha256"])
        # Core independently reloads the original Evidence under its SQL lock.
        # Only the four independent owner receipts belong in this input.
        return policy,effect,history,verify

    persisted=_record_closure(conn,run_id,row[1],read_owner=read_transaction_receipts,
        expected_oci_image=trusted["installation"].pin,
        installation_sha256=pin(runtime,source_sha),confirm_runtime=reload_runtime,admit_database=admit)
    return {"acquisition":acquisition.report,"core":persisted}
