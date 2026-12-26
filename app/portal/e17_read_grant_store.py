"""Private SQLite-backed E17 read grants; never grants on authentication.

This is a durable grant ledger, NOT an ownership resolver or an HTTP endpoint.
Only a trusted provisioning path may call grant/revoke. Production integration
must supply its own authoritative ownership binding and shared transactional
data source before any dossier is exposed.
"""
import sqlite3
import time
import re

from portal.e17_read_scope import READ_PERMISSION, ReadGrant, ReadScope


class ReadGrantStore:
    def __init__(self, connection):
        if not isinstance(connection, sqlite3.Connection):
            raise TypeError("explicit SQLite connection required")
        self.db = connection

    def initialize(self):
        self.db.execute("""CREATE TABLE IF NOT EXISTS e17_read_grants (
            issuer TEXT NOT NULL, audience TEXT NOT NULL,
            subject TEXT NOT NULL, tenant TEXT NOT NULL,
            run_id TEXT NOT NULL, incident_id TEXT NOT NULL,
            context_sha256 TEXT NOT NULL,
            permission TEXT NOT NULL CHECK(permission = 'e17:read'),
            expires_at INTEGER NOT NULL,
            revoked INTEGER NOT NULL DEFAULT 0 CHECK(revoked IN (0,1)),
            PRIMARY KEY (issuer,audience,subject,tenant,run_id,incident_id,
                         context_sha256,permission)
        )""")
        self.db.commit()

    @staticmethod
    def _key(scope):
        if type(scope) is not ReadScope or any(
            type(value) is not str or not value
            for value in (scope.issuer, scope.audience, scope.subject,
                          scope.tenant, scope.run_id, scope.incident_id,
                          scope.context_sha256)
        ):
            raise ValueError("exact read scope required")
        if (len(scope.issuer) > 2048 or len(scope.audience) > 256
                or len(scope.subject) > 255 or len(scope.tenant) > 128
                or not re.fullmatch(r"RUN-[A-F0-9]{16}", scope.run_id)
                or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", scope.incident_id)
                or not re.fullmatch(r"[a-f0-9]{64}", scope.context_sha256)):
            raise ValueError("invalid exact read scope fields")
        return (scope.issuer, scope.audience, scope.subject, scope.tenant,
                scope.run_id, scope.incident_id, scope.context_sha256, READ_PERMISSION)

    def grant(self, scope, expires_at):
        """Trusted provisioning only; revoked scopes cannot be reactivated."""
        key = self._key(scope)
        if type(expires_at) is not int or expires_at <= int(time.time()):
            raise ValueError("future integer expiry required")
        with self.db:
            self.db.execute("""INSERT INTO e17_read_grants
                VALUES (?,?,?,?,?,?,?,?,?,0)
                ON CONFLICT DO UPDATE SET
                    expires_at=excluded.expires_at
                WHERE e17_read_grants.revoked=0""",
                (*key, expires_at))

    def revoke(self, scope):
        """Revocation never creates a grant."""
        key = self._key(scope)
        with self.db:
            self.db.execute("""UPDATE e17_read_grants SET revoked=1
                WHERE issuer=? AND audience=? AND subject=? AND tenant=?
                AND run_id=? AND incident_id=? AND context_sha256=?
                AND permission=?""", key)

    def read(self, scope):
        key = self._key(scope)
        row = self.db.execute("""SELECT expires_at,revoked FROM e17_read_grants
            WHERE issuer=? AND audience=? AND subject=? AND tenant=?
            AND run_id=? AND incident_id=? AND context_sha256=?
            AND permission=?""", key).fetchone()
        if row is None:
            return None
        return ReadGrant(scope, READ_PERMISSION, int(row[0]), bool(row[1]))
