import copy
import unittest
from novashop_lab import collect, records, SCENARIOS
from ingestion_demo import ingest
from novashop_context import decode_signal


class NovaShopReadContextTests(unittest.TestCase):
    def signal(self,scenario,value):
        snapshot=collect(scenario,reader=lambda p,q,t: 995 if q.startswith("min(timestamp(") else value,clock=lambda:1000)
        return ingest(records(snapshot))["incidents"][0]["evidence"][0]

    def test_exact_historical_binding_for_all_scenarios(self):
        for scenario,row in SCENARIOS.items():
            value=1 if row[6]=="boolean" and row[4]=="gt" else row[5]+1 if row[4]=="gt" else 0
            with self.subTest(scenario=scenario):
                signal=self.signal(scenario,value)
                snapshot,incident,link=decode_signal(signal)
                self.assertEqual(snapshot["scenario_id"],scenario)
                self.assertEqual(incident["evidence"],[signal])
                self.assertEqual(link["evidence_asset_id"],signal["enterprise"]["asset_id"])
                self.assertFalse(link["action_authorized"])
                self.assertFalse(link["causality_established"])

    def test_reject_changed_source_identity_asset_and_message(self):
        original=self.signal("NOVASHOP_REDIS_DOWN",0)
        mutations=[("source","event:foreign"),("event_id","foreign"),("sha256","0"*64)]
        for field,value in mutations:
            signal=copy.deepcopy(original)
            signal[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):
                decode_signal(signal)
        for field,value in [("asset_id","NODE-CI-ROOT"),("message",original["enterprise"]["message"].replace('"value":0','"value":1')),("occurred_at","2026-01-01T00:00:00Z")]:
            signal=copy.deepcopy(original)
            signal["enterprise"][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):
                decode_signal(signal)
