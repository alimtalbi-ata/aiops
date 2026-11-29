import unittest
from storage_vendor_catalog import storage_catalog

class StorageCatalogTests(unittest.TestCase):
    def test_contract(self):
        c=storage_catalog()
        self.assertFalse(c["inventory_authority"])
        self.assertEqual(len(c["incidents"]),16)
        self.assertEqual(len({x["incident_type"] for x in c["incidents"]}),16)
        self.assertEqual({x["family"] for x in c["platforms"]},{"SAN","NAS","OBJECT"})
        self.assertEqual(len(c["platforms"]),16)
        for x in c["incidents"]:
            self.assertEqual(x["maturity"],"PLANNED")
            self.assertEqual(x["operational_decision"],"DENY")
            self.assertFalse(x["action_authorized"])
            self.assertFalse(x["production_authorized"])
    def test_fresh_projection(self):
        c=storage_catalog()
        c["incidents"].clear()
        self.assertEqual(len(storage_catalog()["incidents"]),16)
