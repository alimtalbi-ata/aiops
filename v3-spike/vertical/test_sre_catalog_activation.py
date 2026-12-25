import unittest
from sre_catalog_activation import project

class ActivationTests(unittest.TestCase):
    resource = "NODE-CI-ENT-POD-PAY"

    def test_boundary(self):
        self.assertEqual(project(self.resource, 4, 5)["references"], [])
        for tick in (5, 6):
            row = project(self.resource, tick, 5)
            self.assertEqual(len(row["references"]), 1)
            self.assertFalse(row["runtime_registered"])
            self.assertEqual(row["operational_decision"], "DENY")

    def test_invalid_ticks(self):
        for tick in (0, -1, True, "5", None):
            for pair in ((tick, 5), (5, tick)):
                with self.assertRaises(ValueError):
                    project(self.resource, *pair)

    def test_deterministic(self):
        self.assertEqual(project(self.resource, 5, 5), project(self.resource, 5, 5))
