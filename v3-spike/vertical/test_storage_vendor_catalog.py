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
        self.assertEqual(rows["NAS_LATENCY"]["canonical_incident_type"],"NAS_LATENCY")
        self.assertEqual(sum(r["canonical_incident_type"] is not None for r in rows.values()),16)
        from enterprise_incident_portfolio import get_enterprise_incident
        for row in rows.values():
            target=get_enterprise_incident(row["canonical_incident_type"])
            self.assertEqual(target["domain"],"storage")
            self.assertEqual(row["relationship"],"RELATED_NOT_EQUIVALENT")
            self.assertIs(target["action_authorized"],False)
    def test_fresh_projection(self):
        c=storage_catalog()
        c["incidents"].clear()
        self.assertEqual(len(storage_catalog()["incidents"]),16)
