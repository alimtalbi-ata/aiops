"""Private cross-branch LAB qualification. Explicit invocation, no optional skips."""
import base64
from contextlib import contextmanager, closing
from dataclasses import replace
from io import BytesIO
import json
import os
import sqlite3
import time
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import observed_http as evidence
from observed_e17_dossier import SCENARIO
from observed_e17_play_store import ObservedPlayStore, read_ontap_dossier
from observed_enterprise_http_adapter import EnterpriseObservedHTTPAdapter
from observed_receiver_preflight import prepare_receiver_batch_from_play
from portal.e17_authorized_dossier_read import DossierReadState
from test_e17_scoped_read_runtime import RUN, ScopedReadFixture
from test_observed_http_transport import SECRET, signed
import test_storage_play_binding as fixtures

TENANT = "ACME"


def fixture():
    play = fixtures.BindingTests()
    play.setUp()
    plan = prepare_receiver_batch_from_play(play.receipt, SCENARIO, TENANT, RUN)
    acknowledgements = []
    rows = []
    for i, (phase, item) in enumerate(zip(play.receipt["phases"], plan["observations"], strict=True), 1):
        eid = f"EVD-{i:016X}"
        payload = phase["draft"]["evidence_request"]["payload"]
        raw = base64.b64decode(payload["source_packet_base64"], validate=True)
        ack = dict(evidence_id=eid, tenant_id=TENANT, core_run_id=RUN, inserted=True,
                   external_id=item["external_id"], source_sha256=item["source_sha256"],
                   idempotency_key=item["idempotency_key"])
        acknowledgements.append(ack)
        rows.append((eid, TENANT, RUN, item["external_id"], item["idempotency_key"],
                     item["source_sha256"], raw))
    return dict(receipt=play.receipt, expected_sha256=plan["play_receipt_sha256"],
                acknowledgements=acknowledgements), rows


class _LocalCursor(sqlite3.Cursor):
    """Adapt only the driver placeholder convention for the local receiver."""
    def execute(self, query, params=()):
        return super().execute(query.replace("%s", "?"), params)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class _LocalConnection(sqlite3.Connection):
    def cursor(self):
        return super().cursor(factory=_LocalCursor)


@contextmanager
def local_receiver(rows):
    with closing(sqlite3.connect(":memory:", factory=_LocalConnection)) as conn:
        conn.execute("ATTACH ':memory:' AS aiops")
        conn.execute("CREATE TABLE aiops.observed_run_owners(run_id,tenant_id)")
        conn.execute("INSERT INTO aiops.observed_run_owners VALUES (?,?)", (RUN, TENANT))
        conn.execute("""CREATE TABLE aiops.observed_evidence(
            evidence_id,tenant_id,run_id,external_id,idempotency_key,source_sha256,source_bytes)""")
        conn.executemany("INSERT INTO aiops.observed_evidence VALUES (?,?,?,?,?,?,?)", rows)
        conn.execute("PRAGMA query_only=ON")
        yield conn


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.lab = ScopedReadFixture(self)
        self.scope = self.lab.scope
        self.path = self.lab.root / "attachments.db"
        self.data, rows = fixture()
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.store = ObservedPlayStore(self.db)
        self.store.initialize()
        self.enterContext(patch.dict(os.environ, {
            "AIOPS_OBSERVED_HTTP_ENABLED": "1", "AIOPS_OBSERVED_SERVICE_HMAC_SECRET": SECRET,
        }))
        if os.getenv("DEMO_E17_TEST_POSTGRES") != "1":
            self.enterContext(patch.object(evidence, "observed_reader_db", lambda: local_receiver(rows)))
        app = FastAPI()
        app.include_router(evidence.router)
        self.client = self.enterContext(TestClient(app, base_url="https://evidence.test"))
        self.codes = []
        self.after_get = lambda: None
        self.adapter = EnterpriseObservedHTTPAdapter(
            base_url="https://evidence.test", bearer_token=signed(TENANT).split()[1],
            authorization=dict(tenant_id=TENANT, core_run_id=RUN, authorized=True),
            transport=self.transport)

    def transport(self, request, timeout):
        self.assertEqual(request.get_method(), "GET")
        response = self.client.get(request.full_url, headers=dict(request.header_items()),
                                   follow_redirects=False)
        self.codes.append(response.status_code)
        self.after_get()
        body = BytesIO(response.content)
        body.status = response.status_code
        return body

    def tearDown(self):
        self.lab.post.assert_not_called()
        self.lab.policy.assert_not_called()
        self.assertEqual(self.lab.gate.pending, {})

    def record(self, scope=None, **changes):
        self.store.record(scope or self.scope, owners=self.lab.owners, **{**self.data, **changes})

    def read(self):
        return read_ontap_dossier(self.lab.request, RUN, scoped=self.lab.scoped,
                                  owners=self.lab.owners, grant_store=self.lab.grants,
                                  plays=self.store, adapter=self.adapter)

    def test_signed_read_after_attachment_restart(self):
        self.record()
        self.record()
        self.db.close()
        db = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)
        self.addCleanup(db.close)
        self.store = ObservedPlayStore(db)
        self.lab.grant()
        result = self.read()
        self.assertEqual(result.state, DossierReadState.ALLOWED)
        self.assertEqual(self.codes, [200, 200, 200])
        self.assertEqual(result.data["incident_id"], self.scope.incident_id)
        projection = result.data["presentation"]
        self.assertEqual([x["evidence_id"] for x in projection["observations"]],
                         [ack["evidence_id"] for ack in self.data["acknowledgements"]])
        self.assertEqual([x["active_paths"] for x in result.data["symptoms"]["observations"]], [2, 1, 2])
        for key in ("canonical_incident_admitted", "diagnostic_ai_qualified",
                    "action_executed", "gamma_readback_qualified", "production_authorized"):
            self.assertIs(projection[key], False)
        for private in ("source_packet_base64", "source_bytes", self.scope.subject, self.adapter.token):
            self.assertNotIn(private, json.dumps(result.data))

    def test_attaching_does_not_grant_and_foreign_session_cannot_read(self):
        self.record()
        self.assertEqual(self.read().state, DossierReadState.DENIED)
        self.lab.grant()
        self.lab.request = self.lab.login(groups=["foreign-tenant", "noc-n2"])
        self.assertEqual(self.read().state, DossierReadState.DENIED)
        self.assertEqual(self.codes, [])

    def test_grant_without_exact_attachment_never_calls_evidence(self):
        self.record()
        for key in vars(self.scope):
            with self.subTest(field=key):
                other = replace(self.scope, **{key: "another"})
                self.assertIsNone(self.store.load_bound_play(other))
        self.lab.request = self.lab.login(sub="another")
        self.lab.grants.grant(replace(self.scope, subject="another"), int(time.time()) + 600)
        self.assertIsNone(self.read().data)
        self.assertEqual(self.codes, [])

    def test_changed_evidence_during_read_suppresses_projection(self):
        self.record()
        self.lab.grant()

        def change_context():
            self.lab.ctx["evidence"][0]["payload_hash"] = "e" * 64

        self.after_get = change_context
        result = self.read()
        self.assertTrue(self.codes)
        self.assertEqual(result.state, DossierReadState.DENIED)
        self.assertIsNone(result.data)

    def test_revocation_during_get_suppresses_projection(self):
        self.record()
        self.lab.grant()
        self.after_get = lambda: self.lab.grants.revoke(self.scope) if len(self.codes) == 3 else None
        result = self.read()
        self.assertEqual(self.codes, [200, 200, 200])
        self.assertEqual(result.state, DossierReadState.DENIED)
        self.assertIsNone(result.data)

    def test_foreign_service_identity_cannot_read_even_with_viewer_grant(self):
        self.record()
        self.lab.grant()
        self.adapter.token = signed("foreign").split()[1]
        result = self.read()
        self.assertEqual(self.codes, [403])
        self.assertIsNone(result.data)
        self.assertEqual(result.state, DossierReadState.UNAVAILABLE)

    def test_reject_foreign_owner_digest_or_permuted_acknowledgements(self):
        with self.assertRaises(ValueError):
            self.record(replace(self.scope, tenant="elsewhere"))
        with self.assertRaises(ValueError):
            self.record(expected_sha256="0" * 64)
        with self.assertRaises(ValueError):
            self.record(acknowledgements=self.data["acknowledgements"][::-1])
        self.assertIsNone(self.store.load_bound_play(self.scope))

    def test_changed_stored_play_never_reaches_receiver(self):
        self.record()
        self.lab.grant()
        self.db.execute("UPDATE ontap_plays SET play_digest=?", ("0" * 64,))
        self.db.commit()
        result = self.read()
        self.assertEqual(result.state, DossierReadState.UNAVAILABLE)
        self.assertIsNone(result.data)
        self.assertEqual(self.codes, [])

    def test_conflict_cannot_attach_new_actor_or_replace_existing_ids(self):
        self.record()
        foreign = replace(self.scope, subject="another")
        self.data["acknowledgements"][0]["evidence_id"] = "EVD-FFFFFFFFFFFFFFFF"
        with self.assertRaises(ValueError):
            self.record(foreign)
        self.assertIsNone(self.store.load_bound_play(foreign))
        self.assertEqual(self.store.load_bound_play(self.scope)["evidence_ids"][0],
                         "EVD-0000000000000001")
