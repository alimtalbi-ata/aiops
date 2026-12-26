"""Cross-repository LAB test. Add the #1162 app directory to PYTHONPATH."""
import unittest
import os
from dataclasses import replace
from unittest.mock import Mock

import test_observed_e17_dossier as source

from ontap_incident_candidate import incident_candidate, incident_timeline


class E17CompositionTests(unittest.TestCase):
    def setUp(self):
        try:
            from portal.e17_read_scope import ReadOutcome, ReadScope
            from portal.e17_authorized_dossier_read import read_dossier_checked
        except ModuleNotFoundError as exc:
            if exc.name not in ("portal", "portal.e17_read_scope",
                                "portal.e17_authorized_dossier_read"):
                raise
            self.skipTest("requires #1162 portal on PYTHONPATH")
        self.fixture = source.ReaderTests()
        self.fixture.setUp()
        scope = ReadScope(**vars(self.fixture.scope))
        self.fixture.row["scope"] = scope
        self.allowed = (ReadOutcome.ALLOWED, scope)
        self.denied = (ReadOutcome.DENIED, None)
        self.changed = (ReadOutcome.ALLOWED, replace(scope, tenant="other"))
        self.invoke = lambda decisions: read_dossier_checked(
            object(), scope.run_id, Mock(side_effect=decisions), self.fixture.reader)

    def test_allowed(self):
        result = self.invoke([self.allowed, self.allowed])
        self.assertEqual(result.state.value, "ALLOWED")
        self.assertEqual(result.data["incident_id"], self.allowed[1].incident_id)
        self.assertNotIn("scope", result.data)

    def _project_incident(self, scope):
        verified = self.fixture.reader(scope)
        dossier = verified["dossier"]
        candidate = incident_candidate(dossier, scope=scope)
        return {"scope": scope, "dossier": {
            "candidate": candidate,
            "timeline": incident_timeline(candidate, dossier),
        }}

    def test_authorized_incident_projection_and_replay(self):
        from portal.e17_authorized_dossier_read import read_dossier_checked
        scope = self.allowed[1]
        def run():
            return read_dossier_checked(object(), scope.run_id,
                Mock(side_effect=[self.allowed, self.allowed]), self._project_incident)
        first, replay = run(), run()
        self.assertEqual(first.state.value, "ALLOWED")
        self.assertEqual(first.data, replay.data)
        self.assertEqual(first.data["candidate"]["core_run_id"], scope.run_id)
        self.assertEqual(len(first.data["timeline"]["events"]), 3)
        self.assertFalse(first.data["candidate"]["core_admitted"])
        self.assertEqual(self.fixture.adapter.read_source.call_count, 6)

    def test_revocation_after_evidence_read_blocks_incident_projection(self):
        from portal.e17_authorized_dossier_read import read_dossier_checked
        scope = self.allowed[1]
        result = read_dossier_checked(object(), scope.run_id,
            Mock(side_effect=[self.allowed, self.denied]), self._project_incident)
        self.assertEqual(result.state.value, "DENIED")
        self.assertIsNone(result.data)
        self.assertEqual(self.fixture.adapter.read_source.call_count, 3)

    def test_foreign_tenant_after_evidence_read_blocks_incident_projection(self):
        from portal.e17_authorized_dossier_read import read_dossier_checked
        scope = self.allowed[1]
        result = read_dossier_checked(object(), scope.run_id,
            Mock(side_effect=[self.allowed, self.changed]), self._project_incident)
        self.assertEqual(result.state.value, "DENIED")
        self.assertIsNone(result.data)

    def test_initial_denial_does_not_read(self):
        self.assertIsNone(self.invoke([self.denied]).data)
        self.fixture.adapter.read_source.assert_not_called()

    def test_revoke_or_changed_tenant_suppresses_result(self):
        for second in (self.denied, self.changed):
            result = self.invoke([self.allowed, second])
            self.assertEqual(result.state.value, "DENIED")
            self.assertIsNone(result.data)


class GammaLoopbackTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("ONTAP_TEST_CORE_PORT"),
                         "requires isolated Core and PostgreSQL")
    def test_core_mapping_rechecks_persisted_grant_after_core_get(self):
        from http.client import HTTPConnection
        import json
        import sqlite3
        import tempfile
        import threading
        import time
        from contextlib import closing, contextmanager
        from unittest.mock import patch

        import test_e17_identity_binding as donor
        from gamma_observed_e17 import make_gamma_ontap_server
        from observed_e17_play_store import ObservedPlayStore, SCENARIO
        from observed_enterprise_exchange import publish_observed_sources_once
        from ci_ontap_evidence import EvidenceProcess
        import psycopg
        from portal.e17_identity_binding import _live_session
        from portal.e17_read_grant_store import ReadGrantStore
        from portal.e17_read_scope import ReadScope
        from portal.e17_run_ownership_store import RunOwnershipStore

        login = donor.E17IdentityBindingTests()
        self.addCleanup(login.doCleanups)
        login.setUp()
        cookie = login.login()
        actor = _live_session(login.request(cookie)).identity
        fixture = source.ReaderTests()
        fixture.setUp()
        run = fixture.scope.run_id
        scope = ReadScope(actor.issuer, actor.audience, actor.subject,
                          actor.tenant_id, run, login.scope["incident_id"], "d" * 64)
        clock = object()
        gate = Mock(clock=clock)
        gate.action_scope.side_effect = donor.DurableApprovalGate.action_scope
        gate.binding.return_value = scope.context_sha256
        lookup = Mock(return_value=dict(run_id=run, incident_id=scope.incident_id,
                      mode="DEMO", evidence=[{"fixture": True}],
                      lab_action=login.scope["lab_action"]))
        scoped = donor.ScopedSubmission(gate, Mock(clock=clock), lookup, Mock(), Mock())
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = tmp.name + "/grants.sqlite"
        receiver = EvidenceProcess(tmp.name, scope.tenant)
        self.addCleanup(receiver.stop)
        receiver.start()
        # The test provisioner owns both bindings. Neither Demo nor the
        # Evidence service has privileges to create an owner at runtime.
        with psycopg.connect(os.environ["DATABASE_URL"]) as db:
            db.execute("""INSERT INTO aiops.runs(run_id,incident_id,mode,scenario_id,
                       status,idempotency_key) VALUES (%s,%s,'DEMO','E17','CREATED','ci-e17')""",
                       (run, scope.incident_id))
            db.execute("INSERT INTO aiops.observed_run_owners(run_id,tenant_id) VALUES (%s,%s)",
                       (run, scope.tenant))
        source_adapter = receiver.adapter(run)

        @contextmanager
        def open_context():
            with closing(sqlite3.connect(path)) as db:
                yield dict(scoped=scoped, owners=RunOwnershipStore(db),
                           grant_store=ReadGrantStore(db), plays=ObservedPlayStore(db),
                           adapter=source_adapter)

        with open_context() as ctx:
            owners, grants, plays = ctx["owners"], ctx["grant_store"], ctx["plays"]
            owners.initialize()
            grants.initialize()
            plays.initialize()
            owners.record(run, scope.incident_id, scope.tenant, scope.context_sha256)
            grants.grant(scope, int(time.time()) + 600)
            receipt = fixture.row["receipt"]
            exchange = publish_observed_sources_once(
                receipt, SCENARIO, scope.tenant, run, adapter=source_adapter)
            source_ids = [ack["evidence_id"] for ack in exchange["acknowledgements"]]
            plays.record_exchange(scope, owners=owners, receipt=receipt,
                expected_sha256=fixture.row["play_receipt_sha256"],
                exchange=exchange, adapter=source_adapter)

        from bounded_http_transport import get_json
        from ontap_core_publications import OntapCorePublications

        port = int(os.environ["ONTAP_TEST_CORE_PORT"])
        token = os.environ["AIOPS_INTERNAL_TOKEN"]
        ledger = OntapCorePublications(tmp.name + "/publications.sqlite")
        with open_context() as ctx:
            def publish(store):
                return store.publish(scope, plays=ctx["plays"], adapter=source_adapter,
                                     core_port=port, core_token=token)
            receipt = publish(ledger)
            # Replay after a process restart and after loss of the local receipt.
            reopened = OntapCorePublications(ledger.path)
            self.assertEqual(publish(reopened), receipt)
            self.assertEqual(publish(OntapCorePublications(tmp.name + "/retry.sqlite")), receipt)
        published = receipt["core"]["run"]
        self.assertEqual(published["status"], "CREATED")
        with psycopg.connect(os.environ["DATABASE_URL"]) as db:
            self.assertEqual(db.execute(
                "SELECT count(*) FROM aiops.runs WHERE incident_id=%s",
                (published["incident_id"],)).fetchone(), (1,))
            rid = published["run_id"]
            db.execute("INSERT INTO aiops.observed_run_owners(run_id,tenant_id) VALUES (%s,%s)",
                       (rid, scope.tenant))
        with open_context() as ctx:
            attached = reopened.publish_evidence(scope, plays=ctx["plays"], adapter=source_adapter,
                destination=receiver.adapter(rid), core_port=port, core_token=token)
        receiver.start()  # A fresh HTTPS process must recover the committed packets.
        from urllib.error import HTTPError
        with self.assertRaises(HTTPError) as denied_read:
            receiver.adapter(rid, "other-tenant").read_source(
                "other-tenant", rid, exchange["acknowledgements"][0]["external_id"])
        denied_read.exception.close()
        self.assertEqual(denied_read.exception.code, 403)
        with psycopg.connect(os.environ["DATABASE_URL"]) as db:
            self.assertEqual(db.execute("""SELECT count(*) FROM aiops.observed_evidence a
                JOIN aiops.observed_evidence b USING(tenant_id,external_id,source_sha256)
                WHERE a.run_id=%s AND b.run_id=%s AND a.source_bytes=b.source_bytes
                AND a.evidence_id<>b.evidence_id""", (run, rid)).fetchone(), (3,))
        publication = Mock(wraps=OntapCorePublications(ledger.path).for_run)
        phases = ("BASELINE", "DEGRADED", "RESTORED")
        receipts = [dict(ack, phase=phase) for ack, phase in zip(
            exchange["acknowledgements"], phases, strict=True)]
        http = make_gamma_ontap_server(open_context=open_context,
            receipts_for_run=lambda key: receipts if key == run else None,
            enterprise_adapter_for_run=receiver.adapter,
            publication_for_run=publication, core_port=port, core_token=token)
        self.addCleanup(http.server_close)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(http.shutdown)

        if os.environ.get("ONTAP_TEST_BROWSER") == "1":
            from ci_ontap_evidence import exercise_operator
            exercise_operator(http.server_port, cookie, run, source_ids, attached)
            publication.reset_mock()

        def get(*cookies):
            with closing(HTTPConnection("127.0.0.1", http.server_port, timeout=5)) as client:
                client.putrequest("GET", "/api/v1/demo/ontap-core-mapping?run_id=" + run)
                for value in cookies:
                    client.putheader("Cookie", value)
                client.endheaders()
                response = client.getresponse()
                return response.status, json.loads(response.read())

        denied = (404, {"error": "ONTAP_CORE_MAPPING_UNAVAILABLE"})
        with patch("core_read.get_json", wraps=get_json) as transport:
            self.assertEqual(get(), denied)
            self.assertEqual(get(cookie, cookie), denied)
            publication.assert_not_called()
            transport.assert_not_called()
            status, data = get(cookie)
            self.assertEqual(status, 200)
            self.assertEqual(data["source_evidence_ids"], source_ids)
            self.assertEqual(data["published_evidence_ids"], attached["published_evidence_ids"])
            self.assertEqual(len(set(source_ids + data["published_evidence_ids"])), 6)
            self.assertEqual(data["published_core_run_id"], published["run_id"])
            self.assertFalse(data["source_evidence_attached_to_core"])
            publication.assert_called_once_with(run)
            transport.assert_called_once_with(port, token,
                                              "/api/noc/runs/" + published["run_id"])

            def revoke_during_get(*args):
                with open_context() as other:
                    other["grant_store"].revoke(scope)
                return get_json(*args)

            transport.side_effect = revoke_during_get
            self.assertEqual(get(cookie), denied)
            self.assertEqual(transport.call_count, 2)
            with open_context() as other:
                self.assertTrue(other["grant_store"].read(scope).revoked)
            self.assertEqual(get(cookie), denied)
            self.assertEqual(transport.call_count, 2)
