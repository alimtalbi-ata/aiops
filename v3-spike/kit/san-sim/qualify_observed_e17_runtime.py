"""Private cross-branch LAB qualification. Explicit invocation, no optional skips."""
from copy import deepcopy
from contextlib import contextmanager, closing
from dataclasses import replace
from io import BytesIO
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import observed_http as evidence
from observed_e17_dossier import SCENARIO
from observed_e17_capture import load_ontap_capture
from observed_e17_play_store import ObservedPlayStore, read_ontap_dossier, read_ontap_incident_candidate
from observed_enterprise_http_adapter import EnterpriseObservedHTTPAdapter
from observed_enterprise_exchange import publish_observed_sources_once, UnknownPublicationOutcome
from observed_receiver_preflight import prepare_receiver_batch_from_play
from portal.e17_authorized_dossier_read import DossierReadState
from test_e17_scoped_read_runtime import RUN, ScopedReadFixture
from test_observed_http_transport import SECRET, signed
import test_storage_play_binding as fixtures

TENANT = "ACME"
SERVICE_ENV = {"AIOPS_OBSERVED_HTTP_ENABLED": "1", "AIOPS_OBSERVED_SERVICE_HMAC_SECRET": SECRET}
ORIGIN = "https://evidence.test"


def fixture():
    if os.getenv("DEMO_E17_TEST_POSTGRES") == "1":
        # Mandatory capture in CI. A missing, changed or partial play stops the job.
        path = Path(os.environ["RUNNER_TEMP"]) / "ontap-play.json"
        with path.open("rb") as stream:
            return load_ontap_capture(stream, file_sha256=os.environ["ONTAP_CAPTURE_SHA256"])
    play = fixtures.BindingTests()
    play.setUp()
    plan = prepare_receiver_batch_from_play(play.receipt, SCENARIO, TENANT, RUN)
    return dict(receipt=play.receipt, expected_sha256=plan["play_receipt_sha256"])


def receiver():
    app = FastAPI()
    app.include_router(evidence.router)
    return TestClient(app, base_url=ORIGIN)


def service_adapter(transport):
    return EnterpriseObservedHTTPAdapter(
        base_url=ORIGIN, bearer_token=signed(TENANT).split()[1],
        authorization=dict(tenant_id=TENANT, core_run_id=RUN, authorized=True),
        transport=transport)


def response_body(response):
    body = BytesIO(response.content)
    body.status = response.status_code
    return body


def _publish_fixture():
    """Only for the in-process disposable receiver, never the installed origin."""
    methods = []
    with patch.dict(os.environ, SERVICE_ENV), receiver() as client:
        def transport(request, timeout):
            methods.append(request.get_method())
            response = client.request(request.get_method(), request.full_url, content=request.data,
                                      headers=dict(request.header_items()), follow_redirects=False)
            return response_body(response)

        exchange = publish_observed_sources_once(
            fixture()["receipt"], SCENARIO, TENANT, RUN, adapter=service_adapter(transport))
    if (methods != ["POST"] * 3 + ["GET"] * 3
            or not all(ack["inserted"] is True for ack in exchange["acknowledgements"])):
        raise AssertionError("expected three fresh commits and three independent reads")
    return exchange


def seed_ci_exchange():
    """Separate CI setup process. No discovery of installed database credentials."""
    if os.getenv("GITHUB_ACTIONS") != "true" or os.getenv("DEMO_E17_TEST_POSTGRES") != "1":
        raise RuntimeError("disposable PostgreSQL CI service required")
    with patch.dict(os.environ, {
        "AIOPS_OBSERVED_WRITER_DATABASE_URL": "postgresql://demo_writer:writer_ci_only@127.0.0.1:5432/aiops_test",
        "AIOPS_OBSERVED_READER_DATABASE_URL": "postgresql://demo_reader:reader_ci_only@127.0.0.1:5432/aiops_test",
    }):
        exchange = _publish_fixture()
    with (Path(os.environ["RUNNER_TEMP"]) / "ontap-exchange.json").open("x") as stream:
        json.dump(exchange, stream)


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
def local_receiver(path, *, writer=False):
    with closing(sqlite3.connect(":memory:", factory=_LocalConnection)) as conn:
        conn.execute("ATTACH ? AS aiops", (str(path),))
        if not writer:
            conn.execute("PRAGMA query_only=ON")
        with conn:
            yield conn


def seed_local_exchange(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE observed_run_owners(run_id PRIMARY KEY,tenant_id)")
        db.execute("INSERT INTO observed_run_owners VALUES (?,?)", (RUN, TENANT))
        db.execute("""CREATE TABLE observed_evidence(
            evidence_id PRIMARY KEY,tenant_id,run_id,external_id,idempotency_key,source_sha256,
            source_bytes, UNIQUE(tenant_id,run_id,external_id), UNIQUE(tenant_id,run_id,idempotency_key))""")
    with patch.object(evidence, "observed_writer_db", lambda: local_receiver(path, writer=True)):
        return _publish_fixture()


class RuntimeFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.getenv("DEMO_E17_TEST_POSTGRES") == "1":
            if os.getenv("AIOPS_OBSERVED_WRITER_DATABASE_URL"):
                raise RuntimeError("reader process must not carry a writer credential")
            path = Path(os.environ["RUNNER_TEMP"]) / "ontap-exchange.json"
            cls.exchange = json.loads(path.read_text())
        else:
            directory = cls.enterClassContext(TemporaryDirectory())
            path = Path(directory) / "receiver.db"
            cls.enterClassContext(patch.object(evidence, "observed_reader_db", lambda: local_receiver(path)))
            cls.exchange = seed_local_exchange(path)

    def setUp(self):
        self.lab = ScopedReadFixture(self)
        self.scope = self.lab.scope
        self.path = self.lab.root / "attachments.db"
        self.exchange = deepcopy(self.exchange)
        self.data = fixture()
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.store = ObservedPlayStore(self.db)
        self.store.initialize()
        self.enterContext(patch.dict(os.environ, SERVICE_ENV))
        self.client = self.enterContext(receiver())
        self.codes = []
        self.after_get = lambda: None
        self.adapter = service_adapter(self.transport)

    def transport(self, request, timeout):
        self.assertEqual(request.get_method(), "GET")
        response = self.client.get(request.full_url, headers=dict(request.header_items()),
                                   follow_redirects=False)
        self.codes.append(response.status_code)
        self.after_get()
        return response_body(response)

    def tearDown(self):
        self.lab.post.assert_not_called()
        self.lab.policy.assert_not_called()
        self.assertEqual(self.lab.gate.pending, {})

    def record(self, scope=None, **changes):
        data = dict(self.data, acknowledgements=self.exchange["acknowledgements"])
        self.store.record(scope or self.scope, owners=self.lab.owners, **{**data, **changes})

    def attach_exchange(self):
        self.store.record_exchange(self.scope, owners=self.lab.owners, exchange=self.exchange,
                                   adapter=self.adapter, **self.data)

    def read(self):
        return read_ontap_dossier(self.lab.request, RUN, scoped=self.lab.scoped,
                                  owners=self.lab.owners, grant_store=self.lab.grants,
                                  plays=self.store, adapter=self.adapter)


class CaptureTests(unittest.TestCase):
    def test_digest_required_and_duplicate_fields_rejected(self):
        raw = b'{"complete":false,"complete":true}'
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            load_ontap_capture(BytesIO(raw), file_sha256="0" * 64)
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            load_ontap_capture(BytesIO(raw), file_sha256=hashlib.sha256(raw).hexdigest())

    def test_manual_binding_fixture_is_not_an_observer_capture(self):
        original = fixtures.BindingTests()
        original.setUp()
        raw = json.dumps(original.receipt).encode()
        with self.assertRaisesRegex(ValueError, "completed simulator capture"):
            load_ontap_capture(BytesIO(raw), file_sha256=hashlib.sha256(raw).hexdigest())


class RuntimeTests(RuntimeFixture):
    def test_authorized_incident_candidate_uses_three_server_evidence_reads(self):
        self.attach_exchange()
        self.lab.grant()
        self.codes.clear()
        result = read_ontap_incident_candidate(
            self.lab.request, RUN, scoped=self.lab.scoped, owners=self.lab.owners,
            grant_store=self.lab.grants, plays=self.store, adapter=self.adapter)
        self.assertEqual(result.state, DossierReadState.ALLOWED)
        self.assertEqual(self.codes, [200] * 3)
        candidate = result.data["candidate"]
        timeline = result.data["timeline"]
        self.assertEqual(candidate["evidence_ids"],
                         [x["evidence_id"] for x in self.exchange["acknowledgements"]])
        self.assertEqual([x["phase"] for x in timeline["events"]],
                         ["BASELINE", "DEGRADED", "RESTORED"])
        self.assertFalse(candidate["core_admitted"])
        self.assertEqual(timeline["diagnosis_status"], "NOT_EXECUTED")
        self.assertNotIn(self.adapter.token, json.dumps(result.data))

    def test_revoked_candidate_during_server_get_returns_no_data(self):
        self.attach_exchange()
        self.lab.grant()
        self.codes.clear()
        self.after_get = lambda: self.lab.grants.revoke(self.scope) if len(self.codes) == 3 else None
        result = read_ontap_incident_candidate(
            self.lab.request, RUN, scoped=self.lab.scoped, owners=self.lab.owners,
            grant_store=self.lab.grants, plays=self.store, adapter=self.adapter)
        self.assertEqual(result.state, DossierReadState.DENIED)
        self.assertIsNone(result.data)
        self.assertEqual(self.codes, [200] * 3)

    def test_signed_read_after_attachment_restart(self):
        self.attach_exchange()
        self.assertEqual(self.codes, [200] * 3)
        self.codes.clear()
        self.assertEqual(self.read().state, DossierReadState.DENIED)
        self.assertEqual(self.codes, [])
        self.db.close()
        db = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)
        self.addCleanup(db.close)
        self.store = ObservedPlayStore(db)
        self.lab.grant()
        self.adapter = service_adapter(self.transport)
        result = self.read()
        self.assertEqual(result.state, DossierReadState.ALLOWED)
        self.assertEqual(self.codes, [200, 200, 200])
        self.assertEqual(result.data["incident_id"], self.scope.incident_id)
        projection = result.data["presentation"]
        self.assertEqual([x["evidence_id"] for x in projection["observations"]],
                         [ack["evidence_id"] for ack in self.exchange["acknowledgements"]])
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

    def assert_no_attachment(self):
        for table in ("ontap_plays", "ontap_viewers"):
            self.assertEqual(self.db.execute(f"SELECT count(*) FROM {table}").fetchone(), (0,))

    def test_incomplete_or_foreign_exchange_denied_before_get(self):
        for section, key, value in (
                (self.exchange, "packet_count", 3.0),
                (self.exchange, "tenant_id", "foreign"),
                (self.exchange, "production_authorized", True),
                (self.exchange, "acknowledgements", self.exchange["acknowledgements"][:2]),
                (self.exchange["source_readback"], "core_run_id", "RUN-" + "B" * 16),
                (self.exchange["source_readback"], "matched_count", 2),
                (self.exchange["source_readback"], "write_attempts", False),
                (self.exchange["source_readback"], "source_packet_bytes_verified", False)):
            with self.subTest(field=key), patch.dict(section, {key: value}):
                with self.assertRaises(ValueError):
                    self.attach_exchange()
                self.assert_no_attachment()
        self.assertEqual(self.codes, [])

    def test_mismatched_server_id_stops_before_immutable_attachment(self):
        first, second, _ = self.exchange["acknowledgements"]
        first["evidence_id"], second["evidence_id"] = second["evidence_id"], first["evidence_id"]
        with self.assertRaises(UnknownPublicationOutcome):
            self.attach_exchange()
        self.assertEqual(self.codes, [200])
        self.assert_no_attachment()

    def test_interrupted_verification_reattaches_without_republication(self):
        def interrupt():
            if len(self.codes) == 2:
                raise TimeoutError("interrupted GET")

        self.after_get = interrupt
        with self.assertRaises(TimeoutError):
            self.attach_exchange()
        self.assertEqual(self.codes, [200, 200])
        self.assert_no_attachment()
        self.after_get = lambda: None
        self.attach_exchange()
        self.attach_exchange()
        self.assertEqual(self.codes, [200] * 8)
        self.assertEqual(self.db.execute("SELECT count(*) FROM ontap_viewers").fetchone(), (1,))

    def test_owner_lost_during_last_get_prevents_attachment(self):
        def lose_owner():
            if len(self.codes) == 3:
                with self.lab.db:
                    self.lab.db.execute("DELETE FROM e17_run_ownership WHERE run_id=?", (RUN,))

        self.after_get = lose_owner
        with self.assertRaisesRegex(ValueError, "independent owner"):
            self.attach_exchange()
        self.assertEqual(self.codes, [200] * 3)
        self.assert_no_attachment()

    def test_viewer_insert_failure_rolls_back_play_with_autocommit(self):
        self.db.isolation_level = None
        self.db.execute("""CREATE TRIGGER fail_link BEFORE INSERT ON ontap_viewers
            BEGIN SELECT RAISE(ABORT, 'link failed'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "link failed"):
            self.attach_exchange()
        self.assertFalse(self.db.in_transaction)
        self.assert_no_attachment()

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
            self.record(acknowledgements=self.exchange["acknowledgements"][::-1])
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
        original_id = self.exchange["acknowledgements"][0]["evidence_id"]
        self.exchange["acknowledgements"][0]["evidence_id"] = self.exchange["acknowledgements"][1]["evidence_id"]
        self.exchange["acknowledgements"][1]["evidence_id"] = original_id
        with self.assertRaises(ValueError):
            self.record(foreign)
        self.assertIsNone(self.store.load_bound_play(foreign))
        self.assertEqual(self.store.load_bound_play(self.scope)["evidence_ids"][0], original_id)
