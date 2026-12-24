import copy
import contextlib
import io
from unittest import mock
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

    def test_incomplete_archive_is_not_overwritten_or_retried(self):
        with tempfile.TemporaryDirectory() as folder:
            os.chmod(folder, 0o700)
            first = archive_play(self.receipt, self.scenario, folder)
            path = Path(folder) / first["file"]
            path.write_bytes(b"partial-write")
            with self.assertRaises(FileExistsError):
                archive_play(self.receipt, self.scenario, folder)
            self.assertEqual(path.read_bytes(), b"partial-write")

    def test_rejects_symlink_archive_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            private = Path(folder) / "private"
            private.mkdir(mode=0o700)
            alias = Path(folder) / "alias"
            alias.symlink_to(private, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "pre-provisioned private"):
                archive_play(self.receipt, self.scenario, alias)
            self.assertEqual(list(private.iterdir()), [])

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


    def test_cli_archives_receipt_and_reports_verified_local_only(self):
        from storage_observed_archive import main
        with tempfile.TemporaryDirectory() as folder:
            private = Path(folder) / "private"
            private.mkdir(mode=0o700)
            source = Path(folder) / "receipt.json"
            source.write_text(json.dumps(self.receipt))
            args = ["archive", "--receipt-file", str(source),
                    "--scenario", self.scenario, "--private-directory", str(private)]
            output = io.StringIO()
            with mock.patch("sys.argv", args), contextlib.redirect_stdout(output):
                main()
            result = json.loads(output.getvalue())
            self.assertEqual(result["matched_count"], 3)
            self.assertTrue(result["local_readback_verified"])
            self.assertFalse(result["authenticated_server_readback_qualified"])
            self.assertFalse(result["gamma_readback_qualified"])
            self.assertEqual(len(list(private.iterdir())), 1)

    def test_cli_refuses_symlink_and_fifo_receipts(self):
        from storage_observed_archive import main
        with tempfile.TemporaryDirectory() as folder:
            private = Path(folder) / "private"
            private.mkdir(mode=0o700)
            source = Path(folder) / "receipt.json"
            source.write_text(json.dumps(self.receipt))
            alias = Path(folder) / "alias.json"
            alias.symlink_to(source)
            fifo = Path(folder) / "receipt.fifo"
            os.mkfifo(fifo)
            for candidate in (alias, fifo):
                args = ["archive", "--receipt-file", str(candidate),
                        "--scenario", self.scenario, "--private-directory", str(private)]
                with self.subTest(candidate=candidate), mock.patch("sys.argv", args):
                    with self.assertRaises((ValueError, OSError)):
                        main()
            self.assertEqual(list(private.iterdir()), [])

    def test_cli_refuses_incomplete_receipt_without_creating_archive(self):
        from storage_observed_archive import main
        with tempfile.TemporaryDirectory() as folder:
            private = Path(folder) / "private"
            private.mkdir(mode=0o700)
            source = Path(folder) / "receipt.json"
            forged = copy.deepcopy(self.receipt)
            forged["complete"] = False
            source.write_text(json.dumps(forged))
            args = ["archive", "--receipt-file", str(source),
                    "--scenario", self.scenario, "--private-directory", str(private)]
            with mock.patch("sys.argv", args), self.assertRaises(ValueError):
                main()
            self.assertEqual(list(private.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
