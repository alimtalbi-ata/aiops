"""Real Core, Evidence and Policy HTTP services plus disposable PostgreSQL."""
import hashlib
import json
import os
import unittest
import uuid
from core.v3_e17_lab_ownership import read_tenant
from portal.e17_owned_ingestion import publish_owned
from core_ingest import create_and_persist
from ingestion_demo import ingest
from shared.db import db

class OwnedIngestionTests(unittest.TestCase):
    def setUp(self):
        if (os.getenv("DATABASE_URL")!="postgresql:///aiops_e17_grants"
                or os.getenv("GITHUB_ACTIONS")!="true"):
            self.fail("dedicated CI database required")
        self.token=os.environ["AIOPS_INTERNAL_TOKEN"]
        base=dict(id=uuid.uuid4().hex,kind="metric",source="monitor",
                  resource="NODE-CI-ROOT",severity="critical",tenant="synthetic-demo",synthetic=True)
        self.rows=[base,dict(base,id=uuid.uuid4().hex,kind="log",source="application")]
        self.batch=hashlib.sha256(json.dumps(ingest(self.rows)["incidents"][0],
                         sort_keys=True,separators=(",",":")).encode()).hexdigest()
        self.iid="INC-CI-INGEST-"+self.batch[:32]

    def publish(self,tenant="ACME"):
        return publish_owned(self.rows,tenant=tenant,core_port=1810,token=self.token,evidence_port=1815)

    def test_native_owned_ingestion_evidence_policy_replay(self):
        result=self.publish()
        rid=result["core"]["run"]["run_id"]
        self.assertEqual(result["core"]["run"]["incident_id"],self.iid)
        self.assertEqual(read_tenant(self.iid,rid),"ACME")
        self.assertEqual(len(result["stored_evidence"]),2)
        self.assertFalse(result["production_authorized"])
        self.assertEqual(self.publish(),result)
        with self.assertRaises(ValueError):
            self.publish("OTHER")
        with db() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM aiops.e17_lab_ownership WHERE run_id=%s",(rid,)).fetchone(),(1,))
            self.assertEqual(c.execute("SELECT count(*) FROM aiops.evidence WHERE provenance->>'run_id'=%s",(rid,)).fetchone(),(2,))
            self.assertEqual(c.execute("SELECT state,decision FROM aiops.gates WHERE run_id=%s AND stage='POLICY'",(rid,)).fetchone(),("PASS","SIMULATE"))
            self.assertEqual(c.execute("SELECT count(*) FROM aiops.api_audit WHERE path=%s",("/api/runs/"+rid+"/gates",)).fetchone(),(1,))
            self.assertEqual(c.execute("SELECT count(*) FROM aiops.e17_lab_decision_grants WHERE run_id=%s",(rid,)).fetchone(),(0,))

    def test_legacy_not_adopted(self):
        old=create_and_persist(self.rows,1810,self.token,1815)
        rid=old["core"]["run"]["run_id"]
        self.assertIsNone(read_tenant(self.iid,rid))
        with self.assertRaises(ValueError):
            self.publish()
        self.assertIsNone(read_tenant(self.iid,rid))
