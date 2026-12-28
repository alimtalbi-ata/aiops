import unittest
from unittest.mock import patch

import blind_enterprise_lab as lab


class BlindEnterpriseTest(unittest.TestCase):
    def test_all_pairs(self):
        rows, errors = lab.campaign()
        self.assertEqual(errors, [])
        self.assertEqual(len(rows), 59)
        self.assertTrue(all(r["pair_hits"] == 58 for r in rows))

    def test_labels_rejected(self):
        case = next(lab.catalog())
        row = lab.observation(case, case[5])
        for private in ("scenario_id", "seed", "episode_id", "phase", "expected"):
            with self.assertRaises(ValueError):
                lab.evaluate([dict(row, **{private: case[0]})], lab.graph())

    def test_evidence_mismatch_rejected(self):
        case = next(c for c in lab.catalog() if c[0] == "WAN_LOSS")
        rows = [lab.observation(case, case[5])]
        twin = lab.graph()
        projection = lab.correlate_observations(rows, twin, through_tick=2)
        projection["detection_review"]["assessments"][0]["signal_refs"][0]["sha256"] = "0"*64
        with patch.object(lab, "correlate_observations", return_value=projection):
            with self.assertRaisesRegex(ValueError, "unbound canonical"):
                lab.evaluate(rows, twin)
