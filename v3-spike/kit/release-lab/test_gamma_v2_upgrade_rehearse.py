import unittest
from gamma_v2_upgrade_rehearse import isolate, transition, CHANGED_ACTIVE, ROLES, PERSIST

class DrillTests(unittest.TestCase):
    def setUp(self):
        self.config = {"services": {k: dict(networks={"backend": None}, ports=["18080:80"],
                                            volumes=["/live:/data"]) for k in ROLES}}
        self.volumes = {k: "test-"+k for k in PERSIST}

    def test_isolation(self):
        result = isolate(self.config, self.volumes)
        self.assertEqual(len(result["services"]), 11)
        self.assertEqual(result["networks"], {"backend":{"internal":True}})
        self.assertNotIn("/live", str(result))
        self.assertNotIn("18080", str(result))
        self.assertIn("/live", str(self.config))
        self.assertEqual(len(result["volumes"]), 4)

    def test_host(self):
        self.config["services"]["gamma"]["network_mode"] = "host"
        with self.assertRaises(ValueError):
            isolate(self.config, self.volumes)

    def test_transition(self):
        old = {k:k for k in ROLES}
        new = dict(old, **{k:"new-"+k for k in CHANGED_ACTIVE})
        transition(old, new)
        transition(new, old)
        new["postgres"] = "recreated"
        with self.assertRaises(ValueError):
            transition(new, old)
