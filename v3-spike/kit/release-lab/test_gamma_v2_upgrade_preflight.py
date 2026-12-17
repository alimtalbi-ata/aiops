import unittest
from gamma_v2_upgrade_preflight import reconcile, SERVICES, CHANGED_ACTIVE

class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.bom = {n: {"manifest_digest": "sha256:" + "a"*64} for n in SERVICES}
        self.delta = {"changed": sorted(CHANGED_ACTIVE)}
        self.live = {"project": "v3-lab-enterprise", "daemon": "test",
                     "volumes": [str(i) for i in range(9)],
                     "services": {n: {"image_reference": "127.0.0.1:15080/aiops-v3/"+n+"@sha256:"+"a"*64,
                                      "running": True, "health": "healthy"} for n in SERVICES}}
        for name, row in self.live["services"].items():
            row["image_id"] = "sha256:" + "b"*64
            self.bom[name].update(reference=row["image_reference"], engine_image_id=row["image_id"])

    def test_wrong_local_id(self):
        self.live["services"]["gamma"]["image_id"] = "changed"
        with self.assertRaises(ValueError): self.check()

    def check(self):
        return reconcile(self.bom, self.delta, self.live)
    def test_valid(self):
        self.assertFalse(self.check()["migration_authorized"])
    def test_missing_volume(self):
        self.live["volumes"].pop()
        with self.assertRaises(ValueError): self.check()
    def test_missing_service(self):
        del self.live["services"]["gamma"]
        with self.assertRaises(ValueError): self.check()
    def test_wrong_image(self):
        self.live["services"]["gamma"]["image_reference"] = "foreign"
        with self.assertRaises(ValueError): self.check()
    def test_stopped(self):
        self.live["services"]["gamma"]["running"] = False
        with self.assertRaises(ValueError): self.check()
    def test_unhealthy(self):
        self.live["services"]["gamma"]["health"] = "unhealthy"
        with self.assertRaises(ValueError): self.check()
    def test_extra_active_change(self):
        self.delta["changed"].append("postgres")
        with self.assertRaises(ValueError): self.check()

if __name__ == "__main__":
    unittest.main()
