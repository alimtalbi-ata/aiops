"""Private E17 integration using the signed test IdP and real permission checks."""
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import Mock

from starlette.requests import Request

import test_portal_oidc_session as oidc
from e17_scoped_submission import ScopedSubmission
from e17_submission_journal import SubmissionJournal
from hitl_demo import DurableApprovalGate
from portal.e17_authorized_dossier_read import DossierReadState
from portal.e17_read_grant_store import ReadGrantStore
from portal.e17_read_scope import ReadScope
from portal.e17_read_service import read_e17_from_scoped_submission
from portal.e17_run_ownership_store import RunOwnershipStore
from test_e17_submission_journal import Clock

RUN = "RUN-" + "A" * 16
INC = "INC-CI-INGEST-" + "a" * 32


class ScopedReadFixture:
    """Disposable server-side session and independent test provisioning."""

    def __init__(self, case):
        self.oidc = oidc.PortalOIDCCallbackTests()
        self.oidc.setUp()
        case.addCleanup(self.oidc.tearDown)
        temp = tempfile.TemporaryDirectory()
        case.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        clock = Clock(self.root / "world.db")
        self.ctx = {
            "run_id": RUN, "incident_id": INC, "mode": "DEMO",
            "evidence": [{"evidence_id": "EVD-1", "payload_hash": "b" * 64}],
            "lab_action": {"action": "RESET_LAB_HTTP_DELAY",
                           "resource": "NODE-CI-ROOT", "target_id": "c" * 32},
        }
        self.gate = DurableApprovalGate(clock)
        self.policy = Mock(side_effect=AssertionError("unexpected Policy call"))
        self.post = Mock(side_effect=AssertionError("unexpected submission"))
        self.scoped = ScopedSubmission(self.gate, SubmissionJournal(clock),
                                       lambda rid: self.ctx, self.policy, self.post)
        self.db = sqlite3.connect(self.root / "access.db")
        case.addCleanup(self.db.close)
        self.owners = RunOwnershipStore(self.db)
        self.grants = ReadGrantStore(self.db)
        self.owners.initialize()
        self.grants.initialize()
        digest = self.gate.binding(INC, RUN, self.ctx["evidence"])
        self.scope = ReadScope(self.oidc.config["AIOPS_PORTAL_OIDC_ISSUER"],
                               "aiops2-portal", "operator-123", "ACME", RUN, INC, digest)
        self.owners.record(RUN, INC, "ACME", digest)
        self.request = self.login()

    def login(self, **claims):
        _, query = self.oidc.login()
        token = self.oidc.signed_token(query["nonce"], **claims)
        response, _ = self.oidc.callback(query, token)
        self.oidc.assertEqual(response.status_code, 303)
        cookie = "__Host-aiops_portal_session=" + self.oidc.client.cookies.get(
            "__Host-aiops_portal_session")
        return Request({"type": "http", "headers": [(b"cookie", cookie.encode("ascii"))]})

    def grant(self):
        self.grants.grant(self.scope, int(time.time()) + 600)

    def read(self, reader):
        return read_e17_from_scoped_submission(
            self.request, RUN, scoped=self.scoped, owners=self.owners,
            grant_store=self.grants, read_owner_bound=reader)


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.lab = ScopedReadFixture(self)
        self.reader = Mock(return_value={"scope": self.lab.scope, "dossier": {"status": "LAB"}})

    def tearDown(self):
        self.lab.post.assert_not_called()
        self.lab.policy.assert_not_called()
        self.assertEqual(self.lab.gate.pending, {})

    def test_allowed_only_after_independent_grant(self):
        self.assertEqual(self.lab.read(self.reader).state, DossierReadState.DENIED)
        self.reader.assert_not_called()
        self.lab.grant()
        result = self.lab.read(self.reader)
        self.assertEqual(result.state, DossierReadState.ALLOWED)
        self.assertEqual(result.data, {"status": "LAB"})
        self.reader.assert_called_once_with(self.lab.scope)

    def test_other_subject_and_other_tenant_denied(self):
        self.lab.grant()
        for claims in ({"sub": "other"}, {"groups": ["foreign-tenant", "noc-n2"]}):
            self.lab.request = self.lab.login(**claims)
            self.assertEqual(self.lab.read(self.reader).state, DossierReadState.DENIED)
        self.reader.assert_not_called()

    def test_revoke_during_read_suppresses_data(self):
        self.lab.grant()
        self.reader.side_effect = lambda scope: self.lab.grants.revoke(scope) or self.reader.return_value
        result = self.lab.read(self.reader)
        self.reader.assert_called_once_with(self.lab.scope)
        self.assertEqual(result.state, DossierReadState.DENIED)
        self.assertIsNone(result.data)

    def test_changed_evidence_denied_before_reader(self):
        self.lab.grant()
        self.lab.ctx["evidence"][0]["payload_hash"] = "e" * 64
        self.assertEqual(self.lab.read(self.reader).state, DossierReadState.DENIED)
        self.reader.assert_not_called()

    def test_logout_invalidates_read(self):
        self.lab.grant()
        response = self.lab.oidc.client.post("/auth/oidc/logout",
            headers={"Origin": "https://portal.example.test"})
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.lab.read(self.reader).state, DossierReadState.DENIED)
        self.reader.assert_not_called()
