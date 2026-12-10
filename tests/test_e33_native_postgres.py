"""Native PostgreSQL proof, using an explicitly disposable CI database only."""
from dataclasses import replace
import os
import unittest

from portal.e33_core_permission_source import read_grant, read_tenant
from portal.e33_decision_permission import DecisionScope
from shared.db import db

DB = "aiops_e33_permission_ci"
RUN = "RUN-" + "A" * 16
EXT = "N8N-LAB-VCENTER_API_DOWN-CHECK1"
INC = "INC-" + EXT
SCOPE = DecisionScope("issuer-fixture", "portal-fixture", "operator-fixture", "synthetic-demo",
                      RUN, INC, "N8N-" + "b"*32, "c"*64, "d"*32)


class NativeE33Grant(unittest.TestCase):
    def test_explicit_canonical_grant_and_revocation(self):
        self.assertEqual(os.getenv("GITHUB_ACTIONS"), "true")
        self.assertEqual(os.getenv("RUNNER_ENVIRONMENT"), "github-hosted")
        self.assertEqual(os.getenv("DATABASE_URL"), "postgresql:///" + DB)
        with db() as c:
            self.assertEqual(c.execute("select current_database()").fetchone(), (DB,))
            self.assertEqual(c.execute("SELECT count(*) FROM aiops.e33_lab_decision_grants").fetchone(), (0,))
            c.execute("""INSERT INTO aiops.incidents
                (incident_id,external_id,title,severity,state,opened_at,source,synthetic,payload)
                VALUES (%s,%s,'synthetic CI','P3','OPEN',now(),'n8n-lab',true,
                       '{"tenant":"synthetic-demo","family":"VCENTER_API_DOWN","event_id":"CHECK1"}')""",
                      (INC, EXT))
            c.execute("""INSERT INTO aiops.runs
                (run_id,incident_id,mode,scenario_id,status,idempotency_key)
                VALUES (%s,%s,'DEMO','N8N-SYNTHETIC-INTAKE','CREATED',%s)""", (RUN, INC, EXT))
        self.assertEqual(read_tenant(INC, RUN), "synthetic-demo")
        self.assertIsNone(read_grant(SCOPE), "canonical ownership does not grant approval")
        with db() as c:
            c.execute("""INSERT INTO aiops.e33_lab_decision_grants
                (run_id,incident_id,tenant_id,issuer,audience,subject,review_id,target_id,plan_sha256,
                 permission,expires_at,revoked)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'e33:decide',
                        floor(extract(epoch FROM clock_timestamp()))::bigint+3600,false)""",
                      (RUN,INC,SCOPE.tenant,SCOPE.issuer,SCOPE.audience,SCOPE.subject,
                       SCOPE.review_id,SCOPE.target_id,SCOPE.plan_sha256))
        self.assertEqual(read_grant(SCOPE).permission, "e33:decide")
        for field, value in (("subject","other"),("tenant","other"),("run_id","RUN-"+"B"*16),
                             ("incident_id",INC+"X"),("review_id","N8N-"+"0"*32),
                             ("target_id","0"*32),("plan_sha256","0"*64)):
            with self.subTest(field=field):
                self.assertIsNone(read_grant(replace(SCOPE, **{field:value})))
        with db() as c:
            c.execute("UPDATE aiops.runs SET status='WAITING' WHERE run_id=%s", (RUN,))
        self.assertIsNone(read_grant(SCOPE))
        with db() as c:
            c.execute("UPDATE aiops.runs SET status='CREATED' WHERE run_id=%s", (RUN,))
            c.execute("UPDATE aiops.e33_lab_decision_grants SET revoked=true WHERE run_id=%s", (RUN,))
        self.assertIsNone(read_grant(SCOPE))
        with db() as c:
            c.execute("UPDATE aiops.e33_lab_decision_grants SET revoked=false,expires_at=1 WHERE run_id=%s", (RUN,))
        self.assertIsNone(read_grant(SCOPE))
