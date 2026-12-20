"""Check all 42 Storage fixtures against the existing Enterprise synthetic ingest contract."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2] / "vertical"))
from ingestion_demo import ingest
from multivendor_catalog import catalog
from storage_ingestion_adapter import records, preview

class StorageIngestionTests(unittest.TestCase):
    def test_all_42_scenarios_correlate_without_action(self):
        for row in catalog()["scenarios"]:
            with self.subTest(scenario=row["id"]):
                batch=records(row["id"])
                result=ingest(batch)
                self.assertEqual(len(result["incidents"]),1)
                incident=result["incidents"][0]
                self.assertEqual(incident["alert_count"],4)
                self.assertEqual(incident["policy"],"DENY")
                self.assertEqual(incident["rca"]["status"],"UNKNOWN")
                self.assertFalse(incident["production_authorized"])
                self.assertFalse(preview(row["id"])["enterprise_publication_performed"])
    def test_rejects_unqualified_scenarios_and_invalid_ticks(self):
        for scenario,tick in (("storage.block.unknown.capacity",1),
                              ("storage.block.powermax.capacity",0),
                              ("storage.block.powermax.capacity",10001),
                              ("storage.block.powermax.capacity",True)):
            with self.subTest(scenario=scenario,tick=tick):
                with self.assertRaises(ValueError):
                    records(scenario,tick)
    def test_independent_incident_identity_for_every_scenario_and_tick(self):
        identities = set()
        for row in catalog()["scenarios"]:
            for tick in (1, 2):
                result = ingest(records(row["id"], tick))
                incident = result["incidents"][0]
                self.assertNotIn(incident["id"], identities)
                identities.add(incident["id"])
        self.assertEqual(len(identities), 84)
    def test_tick_identity_is_deterministic_and_distinct(self):
        key="storage.nas.ontap-nas.quota-saturated"
        self.assertEqual(records(key,1),records(key,1))
        self.assertNotEqual(records(key,1),records(key,2))
if __name__=="__main__":
    unittest.main()
