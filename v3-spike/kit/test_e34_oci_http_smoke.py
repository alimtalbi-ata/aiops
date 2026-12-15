"""Focused offline checks for the installed-LAB E34 smoke verifier."""
import unittest
from e34_oci_http_smoke import verify

RUN = "RUN-0123456789ABCDEF"

def payload(run):
    return {"classification": "E34_OCI_LIVE_CORE_EVIDENCE", "run_id": run,
            "core_authenticated": True, "evidence_live_readback": True,
            "production_authorized": False, "operational_decision": "DENY",
            "worker_temporal_verified": False, "e34_full_report_verified": False,
            "evidence_ids": {role: "EVD-" + format(i + 1, "016X")
                             for i, role in enumerate(("BASELINE", "FAULT", "REFRESH"))}}

class SmokeTests(unittest.TestCase):
    def fetch(self, run):
        return (200, payload(run)) if run == RUN else (503, {"error": "DENY"})
    def test_exact_run_and_foreign_denial(self):
        result = verify(RUN, self.fetch)
        self.assertEqual(result["result"], "PASS")
        self.assertFalse(result["oci_installation_verified"])
    def test_foreign_accepted_rejected(self):
        with self.assertRaises(ValueError):
            verify(RUN, lambda run: (200, payload(run)))
    def test_worker_claim_rejected(self):
        def fetch(run):
            status, body = self.fetch(run)
            if status == 200:
                body["worker_temporal_verified"] = True
            return status, body
        with self.assertRaises(ValueError):
            verify(RUN, fetch)
    def test_missing_evidence_rejected(self):
        def fetch(run):
            status, body = self.fetch(run)
            if status == 200:
                del body["evidence_ids"]["FAULT"]
            return status, body
        with self.assertRaises(ValueError):
            verify(RUN, fetch)
    def test_bad_run_rejected_before_io(self):
        with self.assertRaises(ValueError):
            verify("RUN-FOREIGN", lambda run: self.fail("unexpected network"))
if __name__ == "__main__":
    unittest.main()
