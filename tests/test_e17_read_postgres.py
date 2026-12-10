"""E17 read grants on a dedicated GitHub Actions PostgreSQL database."""
from dataclasses import replace
import os
import unittest

from core.v3_e17_lab_ownership import provision
from portal.e17_core_read_source import DossierSummary, read_dossier, read_grant
from portal.e17_read_permission import ReadScope
from shared.db import db

BATCH = "a" * 64
DB = "aiops_e17_read_ci"


class E17Postgres(unittest.TestCase):
    def setUp(self):
        if (os.getenv("GITHUB_ACTIONS") != "true"
                or os.getenv("DATABASE_URL") != "postgresql:///" + DB):
            self.fail("dedicated disposable CI database required")
        with db() as c:
            self.assertEqual(c.execute("select current_database()").fetchone(), (DB,))
            count = c.execute("SELECT count(*) FROM aiops.e17_lab_read_grants").fetchone()
            self.assertEqual(count, (0,), "test requires an empty read grant table")
        run = provision(tenant="ACME", batch_sha256=BATCH, severity="P1")
        self.scope = ReadScope("lab", "portal", "operator-ci", "ACME", run,
                               "INC-CI-INGEST-" + BATCH[:32], "b" * 64)

    def test_native_scope_projection_and_revocation(self):
        s = self.scope
        with db() as c:
            c.execute("""INSERT INTO aiops.e17_lab_decision_grants
                (run_id,incident_id,tenant_id,issuer,audience,subject,resource,target_id,
                 action,context_sha256,permission,expires_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'RESET_LAB_HTTP_DELAY',%s,'e17:decide',
                        floor(extract(epoch FROM clock_timestamp()))::bigint+3600)""",
                      (s.run_id,s.incident_id,s.tenant,s.issuer,s.audience,s.subject,
                       "NODE-CI-E17-TEST","0"*32,s.context_sha256))
        self.assertIsNone(read_grant(s), "decision alone does not grant reading")
        self.assertIsNone(read_dossier(s))
        with db() as c:
            c.execute("""INSERT INTO aiops.e17_lab_read_grants
                (run_id,incident_id,tenant_id,issuer,audience,subject,context_sha256,
                 permission,expires_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,'e17:read',
                        floor(extract(epoch FROM clock_timestamp()))::bigint+3600)""",
                      (s.run_id,s.incident_id,s.tenant,s.issuer,s.audience,s.subject,s.context_sha256))
        self.assertEqual(read_grant(s).permission, "e17:read")
        self.assertEqual(read_dossier(s), DossierSummary(s.run_id,s.incident_id,"P1"))
        for field,value in (("tenant","OTHER"),("subject","other"),("issuer","other"),
                            ("audience","other"),("run_id","RUN-"+"0"*16),
                            ("incident_id","INC-CI-INGEST-"+"c"*32),
                            ("context_sha256","c"*64)):
            with self.subTest(field=field):
                self.assertIsNone(read_dossier(replace(s, **{field:value})))
        with db() as c:
            c.execute("UPDATE aiops.e17_lab_read_grants SET revoked=true WHERE run_id=%s", (s.run_id,))
        self.assertIsNone(read_dossier(s))
        with db() as c:
            c.execute("UPDATE aiops.e17_lab_read_grants SET revoked=false,expires_at=1 WHERE run_id=%s",
                      (s.run_id,))
        self.assertIsNone(read_dossier(s))
        with db() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM aiops.e17_lab_decision_grants").fetchone(), (1,))
