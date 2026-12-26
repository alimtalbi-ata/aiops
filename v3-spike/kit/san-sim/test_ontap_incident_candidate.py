"""Minimal isolated contract tests; no Core/Enterprise writes."""
import unittest
from dataclasses import dataclass
from unittest.mock import patch


@dataclass(frozen=True)
class Scope:
    tenant: str = 'tenant-lab'
    run_id: str = 'RUN-2222222222222222'
    incident_id: str = 'INC-ONTAP-01'
    context_sha256: str = 'a' * 64


def candidate(d, scope=None):
    with patch('portal.e17_read_scope.ReadScope', Scope):
        return incident_candidate(d, scope=scope or Scope())

from ontap_incident_candidate import incident_candidate, incident_timeline, verify_existing_core_binding, read_existing_core_binding, read_authorized_core_binding, reconcile_published_core_run, read_published_core_mapping


def dossier():
    return {
        "synthetic_ui_fixture": True,
        "production_authorized": False,
        "incident_id": "INC-ONTAP-01",
        "presentation": {"tenant_id": "tenant-lab", "core_run_id": "RUN-2222222222222222", "observations": [
            {"evidence_id": "EVD-" + format(i, "016X"), "revision": i,
             "phase": ("BASELINE", "DEGRADED", "RESTORED")[i - 1],
             "verification": "SOURCE_BYTES_VERIFIED_ONLY"}
            for i in (1, 2, 3)
        ]},
    }


class IncidentCandidateTests(unittest.TestCase):
    def test_timeline_rejects_malformed_evidence_and_revision(self):
        import copy
        item = candidate(dossier())
        bad_ids = copy.deepcopy(item)
        bad_ids["evidence_ids"] = [item["evidence_ids"][0]] * 3
        with self.assertRaises(ValueError):
            incident_timeline(bad_ids, dossier())
        missing_ids = copy.deepcopy(item)
        missing_ids["evidence_ids"] = []
        with self.assertRaises(ValueError):
            incident_timeline(missing_ids, dossier())
        unverified = dossier()
        unverified["presentation"]["observations"][1]["verification"] = "UNVERIFIED"
        with self.assertRaises(ValueError):
            incident_timeline(item, unverified)
        bad_revision = dossier()
        bad_revision["presentation"]["observations"][1]["revision"] = 99
        with self.assertRaises(ValueError):
            incident_timeline(item, bad_revision)

    def test_authorized_core_readback_uses_server_e17_scope(self):
        item = candidate(dossier())
        observed = {"classification": "SYNTHETIC_CANONICAL_RUN",
                    "production_authorized": False,
                    "run": {"run_id": item["core_run_id"],
                            "incident_id": item["incident_id"], "mode": "DEMO"}}
        with patch("portal.e17_read_scope.ReadScope", Scope), patch("core_read.read_run", return_value=observed) as reader:
            receipt = read_authorized_core_binding(dossier(), scope=Scope(),
                                                   core_port=18080, token="x" * 32)
        self.assertEqual(receipt["fingerprint"], item["fingerprint"])
        reader.assert_called_once()

    def test_authorized_core_readback_rejects_foreign_e17_before_transport(self):
        changed = dossier()
        changed["presentation"]["tenant_id"] = "foreign"
        with patch("portal.e17_read_scope.ReadScope", Scope), patch("core_read.read_run") as reader:
            with self.assertRaises(ValueError):
                read_authorized_core_binding(changed, scope=Scope(),
                                             core_port=18080, token="x" * 32)
            reader.assert_not_called()

    def test_existing_core_reader_rejects_malformed_candidate_before_transport(self):
        import copy
        item = candidate(dossier())
        for field, value in (("tenant_id", ""), ("evidence_ids", []),
                             ("evidence_ids", [item["evidence_ids"][0]] * 3),
                             ("evidence_ids", ["EVD-INVALID"] * 3)):
            changed = copy.deepcopy(item)
            changed[field] = value
            with self.subTest(field=field, value=value):
                with patch("core_read.read_run") as reader, self.assertRaises(ValueError):
                    read_existing_core_binding(changed, 18080, "x" * 32)
                reader.assert_not_called()

    def test_published_core_mapping_real_loopback_readback(self):
        """Actual authenticated HTTP GET, backed by a stub rather than Enterprise."""
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        run = {"run_id": "RUN-AAAAAAAAAAAAAAAA",
               "incident_id": "INC-CI-INGEST-" + "a" * 32,
               "mode": "DEMO", "status": "CREATED"}
        publication = {"production_authorized": False, "core": {
            "classification": "SYNTHETIC_CANONICAL_RUN",
            "production_authorized": False, "tenant_acl_qualified": False,
            "run": run}}
        token = "z" * 32
        seen = []
        class CoreStub(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.path, self.headers.get("Authorization")))
                if (self.path != "/api/noc/runs/" + run["run_id"]
                        or self.headers.get("Authorization") != "Bearer " + token):
                    self.send_error(403)
                    return
                body = json.dumps({
                    "data_classification": "SYNTHETIC_CANONICAL_RUN",
                    "live_remediation_authorized": False,
                    "tenant_acl_qualified": False,
                    "runtime_authenticated": False,
                    "run": run}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *_):
                pass
        with ThreadingHTTPServer(("127.0.0.1", 0), CoreStub) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with patch("portal.e17_read_scope.ReadScope", Scope):
                    mapped = read_published_core_mapping(
                        dossier(), scope=Scope(), publication=publication,
                        core_port=server.server_port, token=token)
                self.assertEqual(mapped["published_core_run_id"], run["run_id"])
                self.assertFalse(mapped["source_to_core_provenance_verified"])
                self.assertEqual(seen, [
                    ("/api/noc/runs/" + run["run_id"], "Bearer " + token)])
            finally:
                server.shutdown()
                thread.join(timeout=3)

    def test_published_core_mapping_uses_existing_authenticated_reader(self):
        published = {"production_authorized": False, "core": {
            "classification": "SYNTHETIC_CANONICAL_RUN",
            "production_authorized": False, "tenant_acl_qualified": False,
            "run": {"run_id": "RUN-AAAAAAAAAAAAAAAA",
                    "incident_id": "INC-CI-INGEST-" + "a" * 32,
                    "mode": "DEMO", "status": "CREATED"}}}
        with patch("portal.e17_read_scope.ReadScope", Scope), patch(
                "core_read.read_run", return_value=published["core"]) as reader:
            mapped = read_published_core_mapping(dossier(), scope=Scope(),
                                                  publication=published,
                                                  core_port=18080, token="x" * 32)
        self.assertEqual(mapped["published_core_run_id"], "RUN-AAAAAAAAAAAAAAAA")
        self.assertFalse(mapped["source_to_core_provenance_verified"])
        reader.assert_called_once_with(18080, "x" * 32, "RUN-AAAAAAAAAAAAAAAA")

    def test_published_core_mapping_keeps_e17_and_core_ids_distinct(self):
        published = {"production_authorized": False, "core": {
            "classification": "SYNTHETIC_CANONICAL_RUN",
            "production_authorized": False, "tenant_acl_qualified": False,
            "run": {"run_id": "RUN-AAAAAAAAAAAAAAAA",
                    "incident_id": "INC-CI-INGEST-" + "a" * 32,
                    "mode": "DEMO", "status": "CREATED"}}}
        reader = lambda rid: published["core"] if rid == "RUN-AAAAAAAAAAAAAAAA" else None
        with patch("portal.e17_read_scope.ReadScope", Scope):
            result = reconcile_published_core_run(dossier(), scope=Scope(), publication=published, read_run=reader)
            self.assertEqual(result["source_e17_run_id"], Scope().run_id)
            self.assertEqual(result["published_core_run_id"], "RUN-AAAAAAAAAAAAAAAA")
            self.assertFalse(result["source_to_core_provenance_verified"])
            self.assertFalse(result["source_evidence_attached_to_core"])
            self.assertFalse(result["tenant_acl_qualified"])
            import copy
            malformed = copy.deepcopy(published)
            malformed["stored_evidence"] = {"untrusted": True}
            with self.assertRaises(ValueError):
                reconcile_published_core_run(dossier(), scope=Scope(), publication=malformed, read_run=reader)
            with self.assertRaises(ValueError):
                reconcile_published_core_run(dossier(), scope=Scope(), publication=published,
                                             read_run=lambda rid: {"classification": "SYNTHETIC_CANONICAL_RUN",
                                                                    "production_authorized": False,
                                                                    "tenant_acl_qualified": False,
                                                                    "run": dict(published["core"]["run"], status="FAILED")})
            import copy
            for key, value in (("production_authorized", True), ("tenant_acl_qualified", True)):
                bad = copy.deepcopy(published)
                bad["core"][key] = value
                with self.subTest(key=key), self.assertRaises(ValueError):
                    reconcile_published_core_run(dossier(), scope=Scope(), publication=bad, read_run=reader)
            bad = copy.deepcopy(published)
            bad["core"]["run"]["run_id"] = Scope().run_id
            with self.assertRaises(ValueError):
                reconcile_published_core_run(dossier(), scope=Scope(), publication=bad, read_run=reader)

    def test_existing_core_reader_real_loopback_http_transport(self):
        """Real bounded HTTP GET against a local stub, not an Enterprise Core deployment."""
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        item = candidate(dossier())
        token = "t" * 32
        requests = []
        class CoreStub(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append((self.path, self.headers.get("Authorization")))
                if (self.path != "/api/noc/runs/" + item["core_run_id"]
                        or self.headers.get("Authorization") != "Bearer " + token):
                    self.send_error(403)
                    return
                body = json.dumps({
                    "data_classification": "SYNTHETIC_CANONICAL_RUN",
                    "live_remediation_authorized": False,
                    "tenant_acl_qualified": False,
                    "runtime_authenticated": False,
                    "run": {"run_id": item["core_run_id"],
                            "incident_id": item["incident_id"],
                            "mode": "DEMO", "status": "CREATED"}
                }).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *_):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), CoreStub) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                self.assertTrue(read_existing_core_binding(
                    item, server.server_port, token)["core_readback_verified"])
                self.assertEqual(requests, [
                    ("/api/noc/runs/" + item["core_run_id"], "Bearer " + token)])
            finally:
                server.shutdown()
                thread.join(timeout=3)

    def test_existing_core_reader_transport_is_reused(self):
        item = candidate(dossier())
        observed = {"classification": "SYNTHETIC_CANONICAL_RUN",
                    "production_authorized": False,
                    "run": {"run_id": item["core_run_id"],
                            "incident_id": item["incident_id"], "mode": "DEMO"}}
        with patch("core_read.read_run", return_value=observed) as reader:
            result = read_existing_core_binding(item, 18080, "x" * 32)
        reader.assert_called_once_with(18080, "x" * 32, item["core_run_id"])
        self.assertTrue(result["core_readback_verified"])

    def test_existing_core_readback_exact_identity(self):
        item = candidate(dossier())
        observed = {"classification": "SYNTHETIC_CANONICAL_RUN",
                    "production_authorized": False,
                    "run": {"run_id": item["core_run_id"],
                            "incident_id": item["incident_id"], "mode": "DEMO"}}
        result = verify_existing_core_binding(item, read_run=lambda run_id: observed)
        self.assertTrue(result["core_readback_verified"])
        self.assertFalse(result["tenant_acl_qualified"])
        self.assertFalse(result["diagnosis_executed"])

    def test_existing_core_readback_rejects_foreign_or_unqualified(self):
        item = candidate(dossier())
        base = {"classification": "SYNTHETIC_CANONICAL_RUN",
                "production_authorized": False,
                "run": {"run_id": item["core_run_id"],
                        "incident_id": item["incident_id"], "mode": "DEMO"}}
        import copy
        for field, value in (("run_id", "RUN-FFFFFFFFFFFFFFFF"),
                             ("incident_id", "INC-OTHER"), ("mode", "PROD")):
            observed = copy.deepcopy(base)
            observed["run"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_existing_core_binding(item, read_run=lambda _: observed)
        for field, value in (("classification", "UNVERIFIED"),
                             ("production_authorized", True)):
            observed = copy.deepcopy(base)
            observed[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_existing_core_binding(item, read_run=lambda _: observed)
        with self.assertRaises(ValueError):
            verify_existing_core_binding(item, read_run=lambda _: None)

    def test_deterministic_replay(self):
        a = candidate(dossier())
        self.assertEqual(a, candidate(dossier()))
        self.assertFalse(a["core_admitted"])
        self.assertFalse(a["diagnosis_executed"])
        self.assertFalse(a["remediation_executed"])

    def test_missing_phase_denied(self):
        d = dossier()
        d["presentation"]["observations"].pop()
        with self.assertRaises(ValueError):
            candidate(d)

    def test_duplicate_evidence_denied(self):
        d = dossier()
        d["presentation"]["observations"][1]["evidence_id"] = d["presentation"]["observations"][0]["evidence_id"]
        with self.assertRaises(ValueError):
            candidate(d)

    def test_unordered_revisions_denied(self):
        d = dossier()
        d["presentation"]["observations"][1]["revision"] = 0
        with self.assertRaises(ValueError):
            candidate(d)

    def test_untrusted_or_live_denied(self):
        for field, value in (("synthetic_ui_fixture", False), ("production_authorized", True)):
            d = dossier()
            d[field] = value
            with self.assertRaises(ValueError):
                candidate(d)

    def test_relabelled_or_unverified_phase_denied(self):
        for field, value in (("phase", "RESTORED"), ("verification", "UNVERIFIED")):
            d = dossier()
            d["presentation"]["observations"][1][field] = value
            with self.assertRaises(ValueError):
                candidate(d)

    def test_nonconsecutive_revision_denied(self):
        d = dossier()
        d["presentation"]["observations"][2]["revision"] = 4
        with self.assertRaises(ValueError):
            candidate(d)

    def test_changed_evidence_changes_fingerprint(self):
        d = dossier()
        d["presentation"]["observations"][2]["evidence_id"] = "EVD-FFFFFFFFFFFFFFFF"
        self.assertNotEqual(candidate(d)["fingerprint"], candidate(dossier())["fingerprint"])

    def test_foreign_tenant_or_run_denied(self):
        for field in ("tenant_id", "core_run_id"):
            d = dossier()
            d["presentation"][field] = "foreign"
            with self.assertRaises(ValueError):
                candidate(d)

    def test_scope_participates_in_fingerprint(self):
        self.assertNotEqual(candidate(dossier())["fingerprint"],
                            candidate(dossier(), Scope(context_sha256="b" * 64))["fingerprint"])

    def test_timeline_three_verified_phases(self):
        d = dossier()
        for item, phase in zip(d["presentation"]["observations"], ("BASELINE", "DEGRADED", "RESTORED")):
            item["phase"] = phase
        result = incident_timeline(candidate(d), d)
        self.assertEqual([x["phase"] for x in result["events"]],
                         ["BASELINE", "DEGRADED", "RESTORED"])
        self.assertEqual(result["diagnosis_status"], "NOT_EXECUTED")
        self.assertFalse(result["core_admitted"])

    def test_timeline_rejects_relabelled_phase_or_identity(self):
        d = dossier()
        for item, phase in zip(d["presentation"]["observations"], ("BASELINE", "DEGRADED", "RESTORED")):
            item["phase"] = phase
        trusted = candidate(d)
        d["presentation"]["observations"][1]["phase"] = "RESTORED"
        with self.assertRaises(ValueError):
            incident_timeline(trusted, d)
        d["presentation"]["observations"][1]["phase"] = "DEGRADED"
        d["presentation"]["observations"][1]["evidence_id"] = "EVD-FFFFFFFFFFFFFFFF"
        with self.assertRaises(ValueError):
            incident_timeline(trusted, d)


if __name__ == "__main__":
    unittest.main()
