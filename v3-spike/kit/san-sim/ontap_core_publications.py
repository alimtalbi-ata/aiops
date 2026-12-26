"""Private Demo provisioner. Never invoke from a GAMMA GET or an E17 read grant."""
import json
import sqlite3
from contextlib import closing

from core_ingest import create_run
from observed_e17_dossier import make_ontap_reader
from observed_e17_play_store import ObservedPlayStore
from ontap_incident_candidate import incident_candidate, incident_timeline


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

    def publish(self, scope, *, plays, adapter, core_port, core_token):
        """Explicit offline provisioning with a trusted scope and Core write credential."""
        if type(plays) is not ObservedPlayStore:
            raise ValueError("bound play store required")
        read = make_ontap_reader(load_bound_play=plays.load_bound_play, adapter=adapter)
        verified = read(scope)
        if verified["scope"] != scope:
            raise ValueError("foreign ONTAP play")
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
        receipt = dict(core=result["core"], production_authorized=False,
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
