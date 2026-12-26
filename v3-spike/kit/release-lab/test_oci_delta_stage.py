import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from oci_delta_stage import stage


class StageTests(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)

        self.args = {}

        for key in ("base_bom", "partial_bom", "archive"):
            path = root / key
            path.write_bytes(b"fixture")
            self.args[key] = path

    @patch("oci_delta_stage.admit")
    @patch("oci_delta_stage.stage_browser")
    def test_wrong_port_refused(self, browser, admit):
        with self.assertRaises(ValueError):
            stage(port=15080, **self.args)

        admit.assert_not_called()
        browser.assert_not_called()

    @patch("oci_delta_stage.admit")
    @patch("oci_delta_stage.stage_browser")
    def test_admission_failure_no_mutation(self, browser, admit):
        admit.side_effect = ValueError("signature")

        with self.assertRaises(ValueError):
            stage(**self.args)

        browser.assert_not_called()

    @patch("oci_delta_stage.admit")
    @patch("oci_delta_stage.stage_browser")
    def test_invalid_receipt_refused(self, browser, admit):
        admit.return_value = {"result": "UNVERIFIED"}

        with self.assertRaises(ValueError):
            stage(**self.args)

        browser.assert_not_called()

    @patch("oci_delta_stage.admit")
    @patch("oci_delta_stage.stage_browser")
    def test_private_snapshot(self, browser, admit):

        def check(**args):
            for key, original in self.args.items():
                self.assertNotEqual(args[key], original)
                self.assertEqual(
                    args[key].read_bytes(),
                    original.read_bytes(),
                )
            raise ValueError("stop before mutation")

        admit.side_effect = check

        with self.assertRaises(ValueError):
            stage(**self.args)

        browser.assert_not_called()

    @patch("oci_delta_stage.admit")
    @patch("oci_delta_stage.stage_browser")
    def test_missing_input_refused(self, browser, admit):
        self.args["archive"].unlink()

        with self.assertRaises((ValueError, OSError)):
            stage(**self.args)

        admit.assert_not_called()
        browser.assert_not_called()


if __name__ == "__main__":
    unittest.main()
