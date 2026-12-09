"""Native PostgreSQL ownership/grants + existing SQLite named receipt.

Disposable DB and signed RSA fixture session; Policy and LAB lookup fixtures.
"""
from contextlib import closing
from dataclasses import replace
import os
import time
import unittest
import test_e17_named_decision as donor
from core.v3_e17_lab_ownership import provision
from portal.e17_decision_permission import DecisionScope
from portal.e17_core_permission_source import compose_named_decision, read_grant
from shared.db import db


class NativePermissionTests(unittest.TestCase):
    def setUp(self):
        if (os.getenv("DATABASE_URL") != "postgresql:///aiops_e17_grants"
                or os.getenv("GITHUB_ACTIONS") != "true"):
            self.fail("dedicated CI database required")
        with db() as c:
            self.assertEqual(c.execute("select current_database()").fetchone(), ("aiops_e17_grants",))
            c.execute("TRUNCATE aiops.incidents,aiops.runs CASCADE")
        self.fixture = donor.NamedTests("test_named_receipt_reopens_and_cannot_use_legacy_submission")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        batch = "a"*64
        self.iid = "INC-CI-INGEST-" + batch[:32]
        self.rid = provision(tenant="ACME",batch_sha256=batch,severity="P1")
        self.fixture.ctx.update(run_id=self.rid,incident_id=self.iid)
        self.named = compose_named_decision(self.fixture.scoped)
        action = self.fixture.ctx["lab_action"]
        digest = self.fixture.gate.binding(self.iid,self.rid,self.fixture.ctx["evidence"])
        self.scope = DecisionScope("https://idp.example.test/realms/acme","aiops2-portal",
            "operator-123","ACME",self.rid,self.iid,action["resource"],action["target_id"],action["action"],digest)

    def grant(self, *, expires=None):
        s=self.scope
        with db() as c:
            c.execute("INSERT INTO aiops.e17_lab_decision_grants "
                "(run_id,incident_id,tenant_id,issuer,audience,subject,resource,target_id,action,"
                "context_sha256,permission,expires_at) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'e17:decide',%s)",
                (s.run_id,s.incident_id,s.tenant,s.issuer,s.audience,s.subject,s.resource,
                 s.target_id,s.action,s.context_sha256,expires if expires is not None else int(time.time())+600))

    def test_native_ownership_and_explicit_grant_to_named_receipt(self):
        self.assertIsNone(read_grant(self.scope))
        with self.assertRaises(PermissionError):
            self.named.request(self.fixture.req,self.rid)
        self.grant()
        key=self.named.request(self.fixture.req,self.rid)["request_id"]
        result=self.named.decide(self.fixture.req,self.rid,key,True)
        self.assertEqual(result["decision"],"SIMULATE_ONLY")
        stored=self.fixture.gate.read_receipt(result["receipt_id"])
        self.assertEqual(stored["record"]["named_actor"]["subject"],self.scope.subject)
        self.assertEqual(stored["record"]["run_id"],self.rid)
        self.assertEqual(stored["record"]["context_sha256"],self.scope.context_sha256)
        self.fixture.post.assert_not_called()

    def test_revoked_after_request_no_receipt(self):
        self.grant()
        key=self.named.request(self.fixture.req,self.rid)["request_id"]
        with db() as c:
            c.execute("UPDATE aiops.e17_lab_decision_grants SET revoked=true")
        with self.assertRaises(PermissionError):
            self.named.decide(self.fixture.req,self.rid,key,True)
        self.assertEqual(self.fixture.count(),0)
        self.fixture.post.assert_not_called()

    def test_foreign_context_and_expired_grant_denied(self):
        self.grant()
        for delta in ({"tenant":"OTHER"},{"subject":"other"},{"target_id":"d"*32},
                      {"context_sha256":"e"*64},{"run_id":"RUN-"+"0"*16}):
            self.assertIsNone(read_grant(replace(self.scope,**delta)))
        with db() as c:
            c.execute("UPDATE aiops.e17_lab_decision_grants SET expires_at=1")
        self.assertIsNone(read_grant(self.scope))
        with self.assertRaises(PermissionError):
            self.named.request(self.fixture.req,self.rid)
