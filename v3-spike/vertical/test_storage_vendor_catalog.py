import unittest
from storage_vendor_catalog import storage_catalog

class StorageCatalogTests(unittest.TestCase):
    def test_contract(self):
        c=storage_catalog()
        self.assertFalse(c["inventory_authority"])
        self.assertEqual(len(c["incidents"]),16)
        self.assertEqual(len({x["incident_type"] for x in c["incidents"]}),16)
        self.assertEqual({x["family"] for x in c["platforms"]},{"SAN","NAS","OBJECT"})
        self.assertEqual(len(c["platforms"]),15)
        for x in c["incidents"]:
            self.assertEqual(x["maturity"],"PLANNED")
            self.assertEqual(x["operational_decision"],"DENY")
            self.assertFalse(x["action_authorized"])
            self.assertFalse(x["production_authorized"])
    def test_canonical_links(self):
        rows={r["incident_type"]:r for r in storage_catalog()["incidents"]}
        self.assertEqual(rows["SAN_PATH_LOSS"]["canonical_incident_type"],"SAN_MULTIPATH_DEGRADED")
        self.assertEqual(rows["SAN_CAPACITY"]["relationship"],"RELATED_NOT_EQUIVALENT")
        self.assertIsNone(rows["NAS_LATENCY"]["canonical_incident_type"])
        self.assertEqual(sum(r["canonical_incident_type"] is not None for r in rows.values()),4)
    def test_fresh_projection(self):
        c=storage_catalog()
        c["incidents"].clear()
        self.assertEqual(len(storage_catalog()["incidents"]),16)
