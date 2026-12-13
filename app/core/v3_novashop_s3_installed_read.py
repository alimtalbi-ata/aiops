"""Read-only E34 Core adapter; deliberately not bound to any route or caller."""
from copy import deepcopy

from core.v3_novashop_s3_reconcile import SOURCE, _original_from_rows
from shared.novashop_s3_closure import build_plan
from shared.novashop_s3_contract import digest, match, require


def _snapshot(conn, rid, version, admit_database):
    with conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        require(admit_database(conn) is True)
        row = conn.execute(
            """SELECT r.incident_id,r.mode,r.scenario_id,r.status,r.version,
                      i.source,i.synthetic,i.external_id,i.payload
               FROM aiops.runs r JOIN aiops.incidents i ON i.incident_id=r.incident_id
               WHERE r.run_id=%s""", (rid,)).fetchone()
        require(row is not None)
        iid, mode, scenario, status, actual_version, source, synthetic, external, payload = row
        require(match(iid, r"INC-CI-INGEST-[a-f0-9]{32}") and mode == "DEMO"
                and scenario == "CI-INGEST" and status == "CREATED"
                and actual_version == version and source == "v3-synthetic-ingestion"
                and synthetic is True and type(external) is str and iid == "INC-" + external
                and type(payload) is dict and payload.get("classification") == "SYNTHETIC_INGESTION"
                and match(payload.get("batch_sha256"), r"[a-f0-9]{64}")
                and iid == "INC-CI-INGEST-" + payload["batch_sha256"][:32])
        run = dict(run_id=rid, incident_id=iid, mode=mode, scenario_id=scenario, status=status)
        rows = conn.execute(
            """SELECT evidence_id, external_id, provenance, payload_hash, payload
               FROM aiops.evidence WHERE source=%s AND provenance->>'run_id'=%s
               ORDER BY evidence_id LIMIT 4""", (SOURCE, rid)).fetchall()
        canonical = dict(run, version=version, synthetic=True, production_authorized=False)
        return canonical, _original_from_rows(rows, rid, iid, run)


def _prepare_installed(conn, rid, version, *, read_owner, expected_oci_image,
                       installation_sha256, confirm_runtime, admit_database):
    """Call only from an installation-owned provider. No request or archive inputs.

    The provider must identify the installed Core/Evidence/PG/runtime and supply
    live Policy/effect/Temporal/Verify readers. This adapter does not attest or
    bootstrap that provider, write a transition, or authorize any action.
    """
    require(conn.autocommit is True and match(rid, r"RUN-[A-F0-9]{16}")
            and type(version) is int and 1 <= version < 2**31 - 2
            and match(expected_oci_image, r"127\.0\.0\.1:15080/aiops-v3/nova-s3@sha256:[a-f0-9]{64}")
            and match(installation_sha256, r"[a-f0-9]{64}")
            and all(callable(f) for f in (read_owner, confirm_runtime, admit_database)))
    require(confirm_runtime() == installation_sha256)
    first = deepcopy(_snapshot(conn, rid, version, admit_database))
    owner = deepcopy(read_owner())
    require(type(owner) is tuple and len(owner) == 4 and all(type(x) is dict for x in owner))
    plan = build_plan(*first, *owner, expected_oci_image=expected_oci_image)
    # Reread in the reverse order so a change during the evidence join fails closed.
    second_owner = deepcopy(read_owner())
    require(type(second_owner) is tuple and len(second_owner) == 4
            and all(type(x) is dict for x in second_owner) and digest(second_owner) == digest(owner))
    require(digest(_snapshot(conn, rid, version, admit_database)) == digest(first)
            and confirm_runtime() == installation_sha256)
    return dict(plan, classification="NOVASHOP_E34_SIGNED_CORE_READ_ONLY_PLAN",
                installation_sha256=installation_sha256, provider_attested=False,
                core_write_performed=False, action_authorized=False, production_authorized=False)
