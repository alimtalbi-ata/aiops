"""Private Demo provisioner. Never invoke from a GAMMA GET or an E17 read grant."""
import json
import os
import re
import sqlite3
import fcntl
from contextlib import contextmanager
from contextlib import closing

from core_ingest import create_run
from observed_e17_dossier import make_ontap_reader
from observed_e17_play_store import ObservedPlayStore
from ontap_incident_candidate import incident_candidate, incident_timeline


@contextmanager
def _publication_lock(path):
    """Serialize host provisioners across processes without holding a DB transaction."""
    fd = os.open(os.fspath(path) + '.publish.lock', os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


class OntapCorePublications:
    """Host-owned SQLite file, one immutable Core identity per source Run."""

    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS ontap_core_publications (
                source_run TEXT PRIMARY KEY, fingerprint TEXT NOT NULL,
                core_run TEXT UNIQUE NOT NULL, receipt TEXT NOT NULL)""")

    def for_run(self, run_id):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT receipt FROM ontap_core_publications WHERE source_run=?",
                             (run_id,)).fetchone()
        if row is None:
            raise ValueError("no published ONTAP Run")
        return json.loads(row[0])

    def publication_status(self, scope):
        """Read-only Demo status; never provisions Core or Evidence.

        Local receipt state is not proof of Enterprise ACL, provenance,
        diagnosis, remediation, or runtime availability.
        """
        if ((type(scope.tenant) is not str or not scope.tenant)
                or type(scope.run_id) is not str
                or re.fullmatch(r"RUN-[A-F0-9]{16}", scope.run_id) is None):
            raise ValueError("invalid or foreign ONTAP scope")
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT fingerprint, core_run, receipt FROM ontap_core_publications "
                "WHERE source_run=?", (scope.run_id,)).fetchone()
        if row is None:
            return dict(source_run_id=scope.run_id, core_published=False,
                        evidence_copied=False, production_authorized=False,
                        core_readback_verified=False, tenant_acl_qualified=False,
                        evidence_readback_verified=False,
                        source_to_core_provenance_verified=False)
        fingerprint, core_run, raw = row
        receipt = json.loads(raw)
        if receipt.get("source_tenant") != scope.tenant:
            raise ValueError("foreign ONTAP publication tenant")
        core = receipt.get("core", {})
        run = core.get("run", {})
        if (receipt.get("production_authorized") is not False
                or receipt.get("source_fingerprint") != fingerprint
                or run.get("run_id") != core_run
                or run.get("mode") != "DEMO"
                or core.get("production_authorized", False) is not False):
            raise ValueError("invalid ONTAP publication receipt")
        ids = receipt.get("published_evidence_ids")
        if ids is not None and (not isinstance(ids, list)
                                or not ids or any(not isinstance(x, str) or not x for x in ids)
                                or len(set(ids)) != len(ids)):
            raise ValueError("invalid published Evidence receipt")
        return dict(source_run_id=scope.run_id, published_core_run_id=core_run,
                    published_core_incident_id=run.get("incident_id"),
                    source_fingerprint=fingerprint, core_published=True,
                    evidence_copied=ids is not None,
                    published_evidence_ids=list(ids) if ids is not None else [],
                    production_authorized=False, core_readback_verified=False,
                    tenant_acl_qualified=False, evidence_readback_verified=False,
                    source_to_core_provenance_verified=False, diagnosis_executed=False,
                    remediation_executed=False)

    def publish(self, scope, *, plays, adapter, core_port, core_token):
        """Explicit offline provisioning; serialize same-host writers."""
        with _publication_lock(self.path):
            return self._publish_locked(scope, plays=plays, adapter=adapter,
                                        core_port=core_port, core_token=core_token)

    def _publish_locked(self, scope, *, plays, adapter, core_port, core_token):
        """No duplicate Core POST after a completed local publication."""
        if type(plays) is not ObservedPlayStore:
            raise ValueError("bound play store required")
        read = make_ontap_reader(load_bound_play=plays.load_bound_play, adapter=adapter)
        verified = read(scope)
        if verified["scope"] != scope:
            raise ValueError("foreign ONTAP play")
        if type(scope.tenant) is not str or not scope.tenant:
            raise ValueError('missing E17 tenant binding')
        dossier = verified["dossier"]
        candidate = incident_candidate(dossier, scope=scope)
        timeline = incident_timeline(candidate, dossier)
        fingerprint = candidate["fingerprint"]
        # The generic ingestion contract accepts alerts. Only the degraded
        # phase is an alert. Baseline and recovery remain source observations.
        degraded = timeline["events"][1]
        signal = dossier["symptoms"]["observations"][1]
        if signal["phase"] != degraded["phase"] or not 0 <= signal["active_paths"] < signal["expected_paths"]:
            raise ValueError("no verified ONTAP path loss")
        records = [dict(kind="event", synthetic=True, tenant="synthetic-demo",
                        id="ontap-" + fingerprint, source="ontap-paths-" + degraded["phase"].lower(),
                        resource="ontap-paths-" + fingerprint[:16], severity="warning")]
        with closing(sqlite3.connect(self.path)) as db:
            prior = db.execute("SELECT fingerprint FROM ontap_core_publications WHERE source_run=?",
                               (scope.run_id,)).fetchone()
            if prior:
                if prior[0] != fingerprint:
                    raise ValueError("source binding changed")
                return self.for_run(scope.run_id)
        # No SQLite transaction during network I/O. Core derives its own
        # idempotency key from the stable, tenant-separated synthetic event.
        result = create_run(records, core_port, core_token)
        run = result["core"]["run"]
        if run["run_id"] == scope.run_id or run["incident_id"] == scope.incident_id:
            raise ValueError("Core identity overlaps source")
        receipt = dict(core=result["core"], source_tenant=scope.tenant, production_authorized=False,
                       source_fingerprint=fingerprint)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""INSERT INTO ontap_core_publications VALUES (?,?,?,?)
                          ON CONFLICT(source_run) DO NOTHING""",
                       (scope.run_id, fingerprint, run["run_id"], json.dumps(receipt)))
            saved = db.execute("SELECT fingerprint, core_run FROM ontap_core_publications WHERE source_run=?",
                               (scope.run_id,)).fetchone()
            if saved != (fingerprint, run["run_id"]):
                raise ValueError("conflicting Core publication")
        return self.for_run(scope.run_id)

    def publish_evidence(self, scope, *, plays, adapter, destination, core_port, core_token):
        """Serialize Evidence publication and receipt persistence across host processes."""
        with _publication_lock(self.path):
            return self._publish_evidence_locked(scope, plays=plays, adapter=adapter,
                destination=destination, core_port=core_port, core_token=core_token)

    def _publish_evidence_locked(self, scope, *, plays, adapter, destination, core_port, core_token):
        """After independent owner provisioning, copy verified packets to the Core Run.

        No ownership mutation, no browser trigger, no automatic retry after a
        partial exchange. The new IDs refer to copies, never the E17 originals.
        """
        from observed_e17_dossier import SCENARIO, checked_ids, verify_bound_sources
        from observed_enterprise_exchange import publish_observed_sources_once
        from observed_receiver_preflight import prepare_receiver_batch_from_play
        from ontap_incident_candidate import reconcile_published_core_run
        from functools import partial
        from core_read import read_run

        if type(plays) is not ObservedPlayStore:
            raise ValueError("bound play store required")
        row = plays.load_bound_play(scope)
        if not row:
            raise ValueError("missing ONTAP source")
        verified = make_ontap_reader(load_bound_play=lambda _: row, adapter=adapter)(scope)
        publication = self.for_run(scope.run_id)
        mapping = reconcile_published_core_run(verified["dossier"], scope=scope,
            publication=publication, read_run=partial(read_run, core_port, core_token))
        rid = mapping["published_core_run_id"]
        plan = prepare_receiver_batch_from_play(row["receipt"], SCENARIO, scope.tenant, rid)
        if "published_evidence_ids" in publication:
            ids = publication["published_evidence_ids"]
        else:
            exchange = publish_observed_sources_once(
                row["receipt"], SCENARIO, scope.tenant, rid, adapter=destination)
            ids = [ack["evidence_id"] for ack in exchange["acknowledgements"]]
        if set(checked_ids(ids)).intersection(mapping["source_evidence_ids"]):
            raise ValueError("overlapping Evidence identities")
        verify_bound_sources(row["receipt"], plan, ids, adapter=destination)
        if "published_evidence_ids" not in publication:
            updated = dict(publication, published_evidence_ids=ids)
            with closing(sqlite3.connect(self.path)) as db, db:
                cur = db.execute("""UPDATE ontap_core_publications SET receipt=?
                    WHERE source_run=? AND core_run=? AND fingerprint=? AND receipt=?""",
                    (json.dumps(updated), scope.run_id, rid, mapping["source_fingerprint"],
                     json.dumps(publication)))
                if cur.rowcount != 1:
                    raise ValueError("publication changed during Evidence exchange")
        return self.for_run(scope.run_id)
