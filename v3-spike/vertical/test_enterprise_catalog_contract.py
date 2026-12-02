import unittest
from enterprise_catalog_contract import catalog_projection

class CatalogContractTests(unittest.TestCase):
    def test_schema(self):
        p=catalog_projection()
        self.assertEqual(p["schema"],"enterprise-discovery/v1")
        self.assertEqual(len(p["items"]),72)
        self.assertFalse(p["inventory_authority"])
        self.assertEqual(p["asset_types"],sorted({r["asset_type"] for r in p["items"]}))
        keys=set(p["items"][0])
        for r in p["items"]:
            self.assertEqual(set(r),keys)
            self.assertIs(r["action_authorized"],False)
            self.assertIs(r["production_authorized"],False)
            self.assertEqual(r["operational_decision"],"DENY")
    def test_campaign_links_match_discovery(self):
        from enterprise_catalog_v2 import VERSION as V2
        from enterprise_datacenter_scenarios import VERSION as V3
        from enterprise_scenario_crosswalk import scenario_crosswalk
        p=catalog_projection()
        links=p["scenario_links_by_campaign"]
        self.assertEqual(set(links),{V2,V3})
        self.assertEqual(links[V2],scenario_crosswalk())
        self.assertEqual(len(links[V2]),16)
        self.assertEqual(len(links[V3]),8)
        self.assertTrue(all(row["incident_type"] is not None for rows in links.values() for row in rows))
        ids={r["incident_type"] for r in p["items"]}
        for rows in links.values():
            for row in rows:
                self.assertTrue(row["incident_type"] is None or row["incident_type"] in ids)
                self.assertIs(row["action_authorized"],False)
                self.assertIs(row["production_authorized"],False)
                self.assertEqual(row["operational_decision"],"DENY")
    def test_deterministic_and_independent(self):
        p=catalog_projection()
        self.assertEqual(p,catalog_projection())
        p["items"][0]["action_authorized"]=True
        self.assertFalse(catalog_projection()["items"][0]["action_authorized"])
    def test_storage_reference_is_canonical_and_read_only(self):
        p=catalog_projection()
        storage=p["storage_reference"]
        self.assertEqual(storage["schema"],"storage-reference/v1")
        self.assertIs(storage["inventory_authority"],False)
        self.assertEqual(len(storage["platforms"]),15)
        self.assertEqual(len(storage["incidents"]),16)
        canonical={r["incident_type"]:r for r in p["items"]}
        for row in storage["incidents"]:
            self.assertIs(row["action_authorized"],False)
            self.assertIs(row["production_authorized"],False)
            self.assertEqual(row["operational_decision"],"DENY")
            target=row["canonical_incident_type"]
            self.assertIsNotNone(target)
            self.assertEqual(canonical[target]["domain"],"storage")
        storage["incidents"][0]["action_authorized"]=True
        self.assertIs(catalog_projection()["storage_reference"]["incidents"][0]["action_authorized"],False)
if __name__=="__main__": unittest.main()
