"""Offline contract checks for the installed receiver's n8n receipt."""
import unittest
from verify_installed_n8n_binding import verify_binding


class BindingTest(unittest.TestCase):
    def setUp(self):
        self.sha = "a" * 40
        self.daemon = "4652cd30-72c1-44b6-baec-b0b0cf859eb0"
        common = dict(result="PASS", receiver_sha=self.sha, receiver_daemon=self.daemon,
                      execution_submitted=False, production_authorized=False,
                      run_id="RUN-"+"A"*16, incident_id="INC-CI-INGEST-"+"b"*32)
        self.gamma = dict(common, classification="V3_INSTALLED_GAMMA_SYNTHETIC_READBACK",
                          postgres_verified=True, evidence={"ev-1":"a"*64,"ev-2":"b"*64})
        self.n8n = dict(common, classification="V3_INSTALLED_N8N_CANONICAL_ADMISSION",
                        native_cli_exit_success=True, replay_denied=True,
                        evidence=[{"evidence_id":k,"payload_hash":v}
                                  for k,v in self.gamma["evidence"].items()])

    def verify(self, candidate):
        return verify_binding(self.gamma, candidate, receiver_sha=self.sha, receiver_daemon=self.daemon)

    def test_exact_binding(self):
        result = self.verify(self.n8n)
        self.assertEqual(result["evidence"], self.gamma["evidence"])
        self.assertEqual(result["run_id"], self.gamma["run_id"])

    def test_foreign_or_unverified_receipts(self):
        mutations = [
            ("classification", "V3_N8N_CANONICAL_INGESTION_HANDOFF"),
            ("receiver_sha", "b"*40), ("receiver_daemon", self.daemon[:-1]+"1"),
            ("run_id", "RUN-"+"B"*16), ("incident_id", "INC-N8N-LAB-123"),
            ("evidence", [self.n8n["evidence"][0]]*2),
            ("evidence", [self.n8n["evidence"][0], {"evidence_id":"ev-2","payload_hash":"c"*64}]),
            ("replay_denied", False), ("execution_submitted", True), ("production_authorized", True),
        ]
        for key, value in mutations:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    self.verify(dict(self.n8n, **{key:value}))


if __name__ == "__main__":
    unittest.main()
