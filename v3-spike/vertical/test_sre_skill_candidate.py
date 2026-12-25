import unittest
from enterprise_context import digest
from sre_skill_candidate import candidate, SCOPES

class SreCandidateTests(unittest.TestCase):
    def test_exact_scopes_and_digest(self):
        for scope in SCOPES:
            row = candidate(scope)
            self.assertEqual(row["scope"], [scope])
            self.assertEqual(row["sha256"], digest({k:v for k,v in row.items() if k != "sha256"}))
            self.assertEqual(row, candidate(scope))
            self.assertEqual(row["operational_decision"], "DENY")
            for key in ("observed_evidence", "action_authorized", "production_authorized"):
                self.assertIs(row[key], False)

    def test_reject_foreign_scope(self):
        for value in (None, [], "", "NODE-CI-ENT-ESXI-PAR", "NODE-CI-ENT-POD-PAY "):
            with self.assertRaises(ValueError):
                candidate(value)

    def test_scope_isolation(self):
        a,b = sorted(SCOPES)
        self.assertNotEqual(candidate(a)["sha256"], candidate(b)["sha256"])

if __name__ == "__main__":
    unittest.main()
