"""Private persistent exact-Run ownership index; no implicit ownership.

Only an independently authenticated Enterprise ingestion/provisioning path may
record ownership. This store is not itself proof that such a path exists.
"""
import re
import sqlite3

_RUN = re.compile(r"RUN-[A-F0-9]{16}\Z")
_INCIDENT = re.compile(r"INC-CI-INGEST-[a-f0-9]{32}\Z")
_DIGEST = re.compile(r"[a-f0-9]{64}\Z")


class RunOwnershipStore:
    def __init__(self, connection):
        if not isinstance(connection, sqlite3.Connection):
            raise TypeError("explicit SQLite connection required")
        self.db = connection

    def initialize(self):
        self.db.execute("""CREATE TABLE IF NOT EXISTS e17_run_ownership (
            run_id TEXT PRIMARY KEY NOT NULL,
            incident_id TEXT NOT NULL,
            tenant TEXT NOT NULL,
            context_sha256 TEXT NOT NULL
        )""")
        self.db.commit()

    @staticmethod
    def _validate(run_id, incident_id, tenant, digest):
        if (type(run_id) is not str or _RUN.fullmatch(run_id) is None
                or type(incident_id) is not str or _INCIDENT.fullmatch(incident_id) is None
                or type(tenant) is not str or not tenant or len(tenant) > 128
                or type(digest) is not str or _DIGEST.fullmatch(digest) is None):
            raise ValueError("invalid authoritative ownership record")

    def record(self, run_id, incident_id, tenant, context_sha256):
        """Trusted provisioning only. Never transfer an existing Run to another owner."""
        self._validate(run_id, incident_id, tenant, context_sha256)
        with self.db:
            self.db.execute("""INSERT OR IGNORE INTO e17_run_ownership
                (run_id,incident_id,tenant,context_sha256)
                VALUES (?,?,?,?)""", (run_id, incident_id, tenant, context_sha256))
            row = self.db.execute("""SELECT incident_id,tenant,context_sha256
                FROM e17_run_ownership WHERE run_id=?""", (run_id,)).fetchone()
            if row != (incident_id, tenant, context_sha256):
                raise ValueError("immutable Run ownership conflict")

    def resolve(self, incident_id, run_id, context_sha256):
        """Exact identity + context required. Never infer tenant from a session."""
        if (type(run_id) is not str or _RUN.fullmatch(run_id) is None
                or type(incident_id) is not str or _INCIDENT.fullmatch(incident_id) is None
                or type(context_sha256) is not str
                or _DIGEST.fullmatch(context_sha256) is None):
            return None
        row = self.db.execute("""SELECT tenant FROM e17_run_ownership
            WHERE run_id=? AND incident_id=? AND context_sha256=?""",
            (run_id, incident_id, context_sha256)).fetchone()
        return row[0] if row is not None else None
