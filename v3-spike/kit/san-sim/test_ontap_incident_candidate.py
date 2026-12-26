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

from ontap_incident_candidate import incident_candidate, incident_timeline


def dossier():
    return {
        "synthetic_ui_fixture": True,
        "production_authorized": False,
        "incident_id": "INC-ONTAP-01",
        "presentation": {"tenant_id": "tenant-lab", "core_run_id": "RUN-2222222222222222", "observations": [
            {"evidence_id": "EVD-" + format(i, "016X"), "revision": i,\n             "phase": ("BASELINE", "DEGRADED", "RESTORED")[i - 1],\n             "verification": "SOURCE_BYTES_VERIFIED_ONLY"}
            for i in (1, 2, 3)
        ]},
    }


class IncidentCandidateTests(unittest.TestCase):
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
