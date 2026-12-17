import copy
import unittest
from gamma_v2_upgrade_compose import FLAG, verify_delta, verify_environment

class ComposeTests(unittest.TestCase):
    def setUp(self):
        self.before = {"services": {"gamma": {"image": "old", "environment": {"TOKEN": "fake"}}}}
        self.after = copy.deepcopy(self.before)
        self.row = self.after["services"]["gamma"]
        self.row["image"] = "new"
        self.row["environment"][FLAG] = "1"

    def check(self):
        verify_delta(self.before, self.after, {"gamma": {"reference": "old"}},
                     {"gamma": {"reference": "new"}}, {"gamma": "gamma"})

    def test_allowed(self):
        self.check()
        self.assertNotIn(FLAG, self.before["services"]["gamma"]["environment"])

    def test_ports(self):
        self.row["ports"] = ["18080:80"]
        with self.assertRaises(ValueError):
            self.check()

    def test_flag(self):
        del self.row["environment"][FLAG]
        with self.assertRaises(ValueError):
            self.check()

    def test_image(self):
        self.row["image"] = "foreign"
        with self.assertRaises(ValueError):
            self.check()

    def test_glpi_alias(self):
        profile = {"services": {"db": {"image": "db-image"}}}
        bom = {"glpi-db": {"reference": "db-image"}}
        verify_delta(profile, profile, bom, bom, {"db": "glpi-db"})

    def test_live(self):
        verify_environment(self.row, ["TOKEN=fake", FLAG+"=1", "PATH=/bin"], "gamma")

    def test_redacted(self):
        for entries in ([], ["TOKEN=hidden"], ["TOKEN=fake", "TOKEN=hidden"]):
            with self.assertRaises(ValueError) as err:
                verify_environment(self.row, entries, "gamma")
            self.assertNotIn("hidden", str(err.exception))
            self.assertNotIn("fake", str(err.exception))
