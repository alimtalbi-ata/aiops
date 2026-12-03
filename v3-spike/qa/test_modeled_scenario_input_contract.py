"""Reject malformed modeled inputs; no external equipment or runtime claim."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vertical"))
import enterprise_catalog_v2 as v2
import enterprise_datacenter_scenarios as v3
from enterprise_context import normalize
from ingestion_demo import ingest

AT = "2026-01-01T10:00:00Z"
BAD_IDS = ("UNREGISTERED_SCENARIO", "", None, 17, True, [], {})
BAD_SHAPES = (None, [], "scenario", 42, False)
BAD_TICKS = (0, 10001, True, 1.5, "1")

class ModeledInputTests(unittest.TestCase):
    def cases(self):
        for catalog in (v2, v3):
            for ident in catalog.BY_ID:
                yield catalog, ident, catalog.batch(ident, 1, AT)

    def test_all_valid_scenarios_keep_four_signals(self):
        self.assertEqual(len(v2.BY_ID), 16)
        self.assertEqual(len(v3.BY_ID), 8)
        for catalog, ident, records in self.cases():
            with self.subTest(campaign=catalog.VERSION, ident=ident):
                self.assertEqual(len(records), 4)
                for record in records:
                    self.assertEqual(normalize(record["enterprise"], record["kind"]), record["enterprise"])
                result = ingest(records)
                self.assertEqual(len(result["incidents"]), 1)
                self.assertEqual(len(result["incidents"][0]["evidence"]), 4)

    def test_malformed_scenario_ids_and_shapes_rejected_at_ingestion(self):
        for catalog, ident, records in self.cases():
            for value in BAD_IDS:
                with self.subTest(campaign=catalog.VERSION, ident=ident, field="scenario_id", value=value):
                    raw = copy.deepcopy(records[0])
                    raw["enterprise"]["scenario"]["scenario_id"] = value
                    with self.assertRaises(ValueError):
                        ingest([raw])
            for value in BAD_SHAPES:
                with self.subTest(campaign=catalog.VERSION, ident=ident, field="scenario", value=value):
                    raw = copy.deepcopy(records[0])
                    raw["enterprise"]["scenario"] = value
                    with self.assertRaises(ValueError):
                        ingest([raw])

    def test_invalid_generator_ticks_and_ids(self):
        for catalog in (v2, v3):
            for value in BAD_IDS:
                with self.subTest(campaign=catalog.VERSION, bad_id=value):
                    with self.assertRaises(ValueError):
                        catalog.batch(value, 1, AT)
            for ident in catalog.BY_ID:
                for tick in BAD_TICKS:
                    with self.subTest(campaign=catalog.VERSION, ident=ident, tick=tick):
                        with self.assertRaises(ValueError):
                            catalog.batch(ident, tick, AT)

if __name__ == "__main__":
    unittest.main()
