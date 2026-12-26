"""Private, optional ONTAP attachment store for the E17 LAB reader.

Only a trusted server provisioner supplies the scope, original play, independently
retained digest and Evidence acknowledgements. No browser input, grant creation,
network access or Enterprise schema changes. Use a private, dedicated SQLite DB.
"""
import json
import sqlite3

from portal.e17_read_scope import ReadScope
from portal.e17_run_ownership_store import RunOwnershipStore

from observed_e17_dossier import SCENARIO, checked_ids, make_ontap_reader
from observed_receiver_preflight import prepare_receiver_batch_from_play

MAX_RECEIPT_BYTES = 524288


def _actor(scope):
    if type(scope) is not ReadScope:
        raise ValueError("exact server scope required")
    actor = (scope.issuer, scope.audience, scope.subject)
    if any(type(s) is not str or not s.strip() or len(s) > limit
           for s, limit in zip(actor, (2048, 256, 255))):
        raise ValueError("invalid actor")
    return actor


class ObservedPlayStore:
    """One immutable three-phase attachment per Run, with explicit viewer links."""

    def __init__(self, connection):
        if not isinstance(connection, sqlite3.Connection):
            raise TypeError("dedicated SQLite connection required")
        self.db = connection

    def initialize(self):
        self.db.execute("""CREATE TABLE IF NOT EXISTS ontap_plays (
            run_id TEXT NOT NULL PRIMARY KEY, tenant TEXT NOT NULL,
            incident TEXT NOT NULL, context_digest TEXT NOT NULL,
            play_digest TEXT NOT NULL, receipt BLOB NOT NULL,
            evidence_ids TEXT NOT NULL
        )""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS ontap_viewers (
            run_id TEXT NOT NULL REFERENCES ontap_plays(run_id),
            issuer TEXT NOT NULL, audience TEXT NOT NULL, subject TEXT NOT NULL,
            PRIMARY KEY (run_id,issuer,audience,subject)
        )""")

    def record(self, scope, *, owners, receipt, expected_sha256, acknowledgements):
        """Provision from a trusted exchange only. Exact replay is idempotent."""
        actor = _actor(scope)
        if (type(owners) is not RunOwnershipStore or
                owners.resolve(scope.incident_id, scope.run_id, scope.context_sha256) != scope.tenant):
            raise ValueError("independent owner binding required")
        raw = json.dumps(receipt, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, allow_nan=False).encode()
        if len(raw) > MAX_RECEIPT_BYTES:
            raise ValueError("oversized LAB receipt")
        plan = prepare_receiver_batch_from_play(json.loads(raw), SCENARIO, scope.tenant, scope.run_id)
        if type(expected_sha256) is not str or expected_sha256 != plan["play_receipt_sha256"]:
            raise ValueError("unexpected LAB play digest")
        if type(acknowledgements) is not list or len(acknowledgements) != 3:
            raise ValueError("three Evidence acknowledgements required")
        ids = []
        for ack, item in zip(acknowledgements, plan["observations"]):
            if (type(ack) is not dict or type(ack.get("inserted")) is not bool
                    or ack.get("tenant_id") != scope.tenant
                    or ack.get("core_run_id") != scope.run_id
                    or any(ack.get(k) != item[k] for k in
                           ("external_id", "source_sha256", "idempotency_key"))):
                raise ValueError("foreign Evidence acknowledgement")
            ids.append(ack.get("evidence_id"))
        binding = (scope.tenant, scope.incident_id, scope.context_sha256, expected_sha256,
                   raw, json.dumps(checked_ids(ids)))
        if self.db.in_transaction:
            raise RuntimeError("separate provisioning transaction required")
        with self.db:
            self.db.execute("""INSERT INTO ontap_plays VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(run_id) DO NOTHING""", (scope.run_id, *binding))
            row = self.db.execute("""SELECT tenant,incident,context_digest,play_digest,
                receipt,evidence_ids FROM ontap_plays WHERE run_id=?""", (scope.run_id,)).fetchone()
            if tuple(row) != binding:
                raise ValueError("immutable ONTAP attachment conflict")
            self.db.execute("""INSERT INTO ontap_viewers VALUES (?,?,?,?)
                ON CONFLICT DO NOTHING""", (scope.run_id, *actor))

    def load_bound_play(self, scope):
        """One snapshot, restricted to the exact viewer, tenant and dossier context."""
        actor = _actor(scope)
        row = self.db.execute("""SELECT p.receipt,p.play_digest,p.evidence_ids
            FROM ontap_plays AS p JOIN ontap_viewers AS v ON v.run_id=p.run_id
            WHERE v.issuer=? AND v.audience=? AND v.subject=? AND p.tenant=?
            AND p.run_id=? AND p.incident=? AND p.context_digest=?
            AND length(p.receipt)<=?""", (*actor, scope.tenant, scope.run_id,
                scope.incident_id, scope.context_sha256, MAX_RECEIPT_BYTES)).fetchone()
        if row is None:
            return None
        return {"scope": scope, "classification": "SYNTHETIC_LAB_OBSERVED_DRAFTS",
                "receipt": json.loads(row[0]), "play_receipt_sha256": row[1],
                "evidence_ids": json.loads(row[2])}


def read_ontap_dossier(request, run_id, *, scoped, owners, grant_store, plays, adapter):
    """E17 owns session, permission, context and final revalidation."""
    from portal.e17_read_service import read_e17_from_scoped_submission

    if type(plays) is not ObservedPlayStore:
        raise ValueError("explicit ONTAP attachment store required")
    reader = make_ontap_reader(load_bound_play=plays.load_bound_play, adapter=adapter)
    return read_e17_from_scoped_submission(request, run_id, scoped=scoped, owners=owners,
                                           grant_store=grant_store, read_owner_bound=reader)
