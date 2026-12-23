import copy
import json
import os
import tempfile
import unittest
from pathlib import Path

import test_storage_play_binding as fixtures
from storage_observed_archive import archive_play


class ObservedArchiveTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.BindingTests()
        fixture.setUp()
        self.receipt = fixture.receipt
        self.scenario = self.receipt["scenario_id"]

    def test_persists_three_full_packets_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            os.chmod(folder, 0o700)
            result = archive_play(self.receipt, self.scenario, folder)
            self.assertTrue(result["local_readback_verified"])
            self.assertEqual(result["matched_count"], 3)
            self.assertFalse(result["enterprise_publication_performed"])
            path = Path(folder) / result["file"]
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            data = json.loads(path.read_bytes())
            self.assertEqual(len(data["evidence_requests"]), 3)
            self.assertTrue(all(x["payload"]["source_packet_base64"]
                                for x in data["evidence_requests"]))
            with self.assertRaises(FileExistsError):
                archive_play(self.receipt, self.scenario, folder)

    def test_rejects_mutated_source_and_public_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            os.chmod(folder, 0o755)
            with self.assertRaisesRegex(ValueError, "group/world"):
                archive_play(self.receipt, self.scenario, folder)
            os.chmod(folder, 0o700)
            forged = copy.deepcopy(self.receipt)
            forged["phases"][1]["draft"]["evidence_request"]["payload"]["signals"]["active_paths"] = 2
            with self.assertRaises(ValueError):
                archive_play(forged, self.scenario, folder)
            self.assertEqual(list(Path(folder).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
