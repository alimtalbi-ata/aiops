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


    def test_verify_receipt_persistence(self):
        from core.v3_e33_verify_receipt import persist_lab_verify_receipt, _digest
        from core.v3_n8n_admission import project_admission, read_admission_row
        self.assertEqual(os.getenv("GITHUB_ACTIONS"), "true")
        self.assertEqual(os.getenv("RUNNER_ENVIRONMENT"), "github-hosted")
        self.assertEqual(os.getenv("DATABASE_URL"), "postgresql:///" + DB)
        rid = "RUN-" + "C"*16
        ext = "N8N-LAB-VCENTER_API_DOWN-VERIFY1"
        iid = "INC-" + ext
        with db() as c:
            self.assertEqual(c.execute("select current_database()").fetchone(), (DB,))
            c.execute("""INSERT INTO aiops.incidents
                (incident_id,external_id,title,severity,state,opened_at,source,synthetic,payload)
                VALUES (%s,%s,'synthetic Verify CI','P3','OPEN',now(),'n8n-lab',true,
                '{"tenant":"synthetic-demo","family":"VCENTER_API_DOWN","event_id":"VERIFY1"}')""",(iid,ext))
            c.execute("""INSERT INTO aiops.runs
                (run_id,incident_id,mode,scenario_id,status,idempotency_key)
                VALUES (%s,%s,'DEMO','N8N-SYNTHETIC-INTAKE','CREATED',%s)""",(rid,iid,ext))
            core = project_admission(rid,read_admission_row(c,rid))
        proof = dict(classification="V3_E33_DISPOSABLE_VERIFY_INPUT_ONLY",run_id=rid,
            incident_id=iid,canonical_verify=False,core_written=False,production_authorized=False,
            post_action_evidence_published=False,core_status="CREATED",core_version=1,
            sample_count=5,measured_successes=5,measured_verdict="RECOVERED",
            action_sha256="a"*64,probe_sha256="b"*64,policy_consumption_sha256="c"*64,
            core_admission_sha256=_digest(core),review_record_sha256="d"*64,
            evidence_record_sha256="e"*64,original_evidence=[{"fixture":i} for i in range(4)])
        with db() as c:
            # Core requires a configured internal token even for private imports.
            from unittest.mock import patch
            with patch.dict(os.environ, {"AIOPS_INTERNAL_TOKEN":"e33-ci-disposable-only"}):
                from core.main import record_e33_lab_measurement_event_on_connection
            with self.assertRaisesRegex(RuntimeError,"rollback witness"):
                with c.transaction():
                    persist_lab_verify_receipt(c,proof)
                    record_e33_lab_measurement_event_on_connection(c,rid)
                    raise RuntimeError("rollback witness")
            self.assertEqual(c.execute("select count(*) from aiops.command_receipts where run_id=%s",(rid,)).fetchone(),(0,))
            self.assertEqual(c.execute("select count(*) from aiops.run_events where run_id=%s",(rid,)).fetchone(),(0,))
            with c.transaction():
                receipt = persist_lab_verify_receipt(c,proof)
                event = record_e33_lab_measurement_event_on_connection(c,rid)
                self.assertEqual(event["receipt_sha256"],receipt["receipt_sha256"])
                self.assertFalse(event["idempotent"])
        with db() as c:
            self.assertEqual(persist_lab_verify_receipt(c,proof),receipt)
            self.assertTrue(record_e33_lab_measurement_event_on_connection(c,rid)["idempotent"])
            self.assertEqual(c.execute("select count(*) from aiops.run_events where run_id=%s",(rid,)).fetchone(),(1,))
            from core.v3_e33_verify_receipt import read_lab_verify_receipt, project_lab_verify_receipt
            self.assertEqual(read_lab_verify_receipt(c,rid),receipt)
            view=project_lab_verify_receipt(c,rid,authorized_tenant="synthetic-demo")
            self.assertEqual((view["measured_successes"],view["measured_verdict"]),(5,"RECOVERED"))
            self.assertFalse(view["canonical_verify"])
            self.assertFalse(view["learn_authorized"])
            self.assertIsNone(read_lab_verify_receipt(c,"RUN-"+"F"*16))
            with self.assertRaises(ValueError):
                project_lab_verify_receipt(c,rid,authorized_tenant="foreign")

            self.assertEqual(c.execute("select response from aiops.command_receipts where run_id=%s",(rid,)).fetchall(),[(receipt,)])
            self.assertEqual(project_admission(rid,read_admission_row(c,rid)),core)
        for changed in (dict(core_admission_sha256="0"*64),dict(measured_successes=3),
                        dict(measured_successes=3,measured_verdict="NOT_RECOVERED")):
            with self.assertRaises(ValueError):
                with db() as c:
                    persist_lab_verify_receipt(c,{**proof,**changed})
        with db() as c:
            self.assertEqual(c.execute("select count(*) from aiops.command_receipts where run_id=%s",(rid,)).fetchone(),(1,))
            self.assertEqual(project_admission(rid,read_admission_row(c,rid)),core)
        self.assertFalse(receipt["canonical_verify"])
        self.assertFalse(receipt["learn_authorized"])
