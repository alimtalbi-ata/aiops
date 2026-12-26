"""Private, optional ONTAP attachment store for the E17 LAB reader.

Only a trusted server provisioner supplies the scope, original play, independently
retained digest and Evidence exchange. Provisioning can verify existing packets
via GET. No browser input, grant creation, publication or Enterprise schema changes.
"""
import json
import sqlite3

from portal.e17_read_scope import ReadScope
from portal.e17_run_ownership_store import RunOwnershipStore

from observed_e17_dossier import SCENARIO, checked_ids, make_ontap_reader, verify_bound_sources
from observed_receiver_preflight import prepare_receiver_batch_from_play
from observed_source_presentation import project_observed_source_status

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
        """Offline import for a provisioner that already verified the server IDs."""
        raw, plan, ids = self._prepare(scope, owners, receipt, expected_sha256, acknowledgements)
        self._persist(scope, owners, raw, plan, ids)

    def record_exchange(self, scope, *, owners, receipt, expected_sha256, exchange, adapter):
        """Bind a retained publish_observed_sources_once result without resubmitting.

        Use only in trusted server provisioning. Verify the prior readback and
        independently GET the three server IDs before freezing a Run association.
        No SQLite write transaction is held during network I/O.
        """
        if (type(scope) is not ReadScope or type(exchange) is not dict
                or exchange.get("schema") != "aiops.demo.observed-enterprise-source-exchange.v1"
                or exchange.get("tenant_id") != scope.tenant
                or exchange.get("core_run_id") != scope.run_id
                or type(exchange.get("packet_count")) is not int or exchange["packet_count"] != 3
                or any(exchange.get(k) is not False for k in (
                    "full_provenance_envelope_verified", "authenticated_server_readback_qualified",
                    "gamma_readback_qualified", "production_authorized"))):
            raise ValueError("complete scoped source exchange required")
        raw, plan, ids = self._prepare(scope, owners, receipt, expected_sha256,
                                       exchange.get("acknowledgements"))
        prior = project_observed_source_status(exchange.get("source_readback"), plan["observations"])
        if prior["tenant_id"] != scope.tenant or prior["core_run_id"] != scope.run_id:
            raise ValueError("foreign exchange readback")
        verify_bound_sources(json.loads(raw), plan, ids, adapter=adapter)
        self._persist(scope, owners, raw, plan, ids)

    def _check_owner(self, scope, owners):
        if self.db.in_transaction:
            raise RuntimeError("separate provisioning transaction required")
        if (type(owners) is not RunOwnershipStore or type(scope.tenant) is not str
                or owners.resolve(scope.incident_id, scope.run_id, scope.context_sha256) != scope.tenant):
            raise ValueError("independent owner binding required")

    def _prepare(self, scope, owners, receipt, expected_sha256, acknowledgements):
        _actor(scope)
        self._check_owner(scope, owners)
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
        return raw, plan, checked_ids(ids)

    def _persist(self, scope, owners, raw, plan, ids):
        actor = _actor(scope)
        self._check_owner(scope, owners)
        binding = (scope.tenant, scope.incident_id, scope.context_sha256,
                   plan["play_receipt_sha256"], raw, json.dumps(ids))
        # A connection in SQLite autocommit mode would otherwise commit the
        # play even if inserting the viewer link failed.
        self.db.execute("BEGIN")
        try:
            self.db.execute("""INSERT INTO ontap_plays VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(run_id) DO NOTHING""", (scope.run_id, *binding))
            row = self.db.execute("""SELECT tenant,incident,context_digest,play_digest,
                receipt,evidence_ids FROM ontap_plays WHERE run_id=?""", (scope.run_id,)).fetchone()
            if tuple(row) != binding:
                raise ValueError("immutable ONTAP attachment conflict")
            self.db.execute("""INSERT INTO ontap_viewers VALUES (?,?,?,?)
                ON CONFLICT DO NOTHING""", (scope.run_id, *actor))
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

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


def read_ontap_incident_candidate(request, run_id, *, scoped, owners, grant_store, plays, adapter):
    """E17-gated read-only incident projection; revalidate grant after Evidence I/O.

    No Core mutation, no new HTTP route, no browser-provided scope.
    """
    from portal.e17_read_service import read_e17_from_scoped_submission
    from ontap_incident_candidate import incident_candidate, incident_timeline

    if type(plays) is not ObservedPlayStore:
        raise ValueError("explicit ONTAP attachment store required")
    reader = make_ontap_reader(load_bound_play=plays.load_bound_play, adapter=adapter)

    def project(scope):
        verified = reader(scope)
        if verified["scope"] != scope:
            raise ValueError("foreign E17 reader scope")
        dossier = verified["dossier"]
        candidate = incident_candidate(dossier, scope=scope)
        return {"scope": scope, "dossier": {
            "candidate": candidate,
            "timeline": incident_timeline(candidate, dossier),
        }}

    return read_e17_from_scoped_submission(
        request, run_id, scoped=scoped, owners=owners, grant_store=grant_store,
        read_owner_bound=project)


def make_gamma_core_mapping_reader(*, scoped, owners, grant_store, plays, adapter,
                                   publication_for_run, core_read_run,
                                   published_adapter_for_run=None):
    """Trusted optional Demo callback: E17 revalidates after independent Core I/O.

    Publication and Core credentials belong to the host, never to the browser.
    No Core writes, tenant ACL promotion, or inferred ONTAP provenance.
    """
    from portal.e17_read_service import read_e17_from_scoped_submission
    from ontap_incident_candidate import reconcile_published_core_run

    if (type(plays) is not ObservedPlayStore or not callable(publication_for_run)
            or not callable(core_read_run)):
        raise ValueError("explicit trusted Core mapping dependencies required")
    reader = make_ontap_reader(load_bound_play=plays.load_bound_play, adapter=adapter)

    def authorized(request, run_id):
        def project(scope):
            verified = reader(scope)
            if type(verified) is not dict or verified.get("scope") != scope:
                raise ValueError("foreign E17 reader scope")
            publication = publication_for_run(scope.run_id)
            mapping = reconcile_published_core_run(
                verified["dossier"], scope=scope, publication=publication,
                read_run=core_read_run)
            if mapping["source_e17_run_id"] != run_id:
                raise ValueError("foreign Core mapping")
            if "published_evidence_ids" in publication:
                ids = publication["published_evidence_ids"]
                if (publication.get("source_fingerprint") != mapping["source_fingerprint"]
                        or set(checked_ids(ids)).intersection(mapping["source_evidence_ids"])):
                    raise ValueError("foreign Evidence copies")
                row = plays.load_bound_play(scope)
                if row["evidence_ids"] != mapping["source_evidence_ids"]:
                    raise ValueError("source changed during read")
                rid = mapping["published_core_run_id"]
                plan = prepare_receiver_batch_from_play(row["receipt"], SCENARIO, scope.tenant, rid)
                copies = verify_bound_sources(row["receipt"], plan, ids,
                                               adapter=published_adapter_for_run(rid))
                originals = verified["dossier"]["presentation"]["observations"]
                for original, copy in zip(originals, copies["observations"], strict=True):
                    if any(original[key] != copy[key] for key in ("phase", "external_id", "source_sha256")):
                        raise ValueError("published source mismatch")
                mapping["published_evidence_ids"] = list(ids)
            return {"scope": scope, "dossier": mapping}

        result = read_e17_from_scoped_submission(
            request, run_id, scoped=scoped, owners=owners,
            grant_store=grant_store, read_owner_bound=project)
        from portal.e17_authorized_dossier_read import DossierReadState
        if result.state is not DossierReadState.ALLOWED or type(result.data) is not dict:
            raise ValueError("E17 Core mapping unavailable")
        return result.data

    return authorized
