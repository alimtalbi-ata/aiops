"""E34 atomic QA selection contracts."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import oci_delta_transaction as tx


class AtomicSelectionTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_initial_publication(self):
        tx.atomic_write(self.root, {"generation": 1})
        p = self.root / "active-selection.json"
        self.assertEqual(
            json.loads(p.read_bytes()),
            {"generation": 1},
        )
        self.assertEqual(p.stat().st_mode & 0o777, 0o600)

    def test_atomic_replacement(self):
        tx.atomic_write(self.root, {"generation": 1})
        tx.atomic_write(self.root, {"generation": 2})
        self.assertEqual(
            json.loads(
                (self.root / "active-selection.json").read_bytes()
            ),
            {"generation": 2},
        )

    def test_failed_replace_preserves_previous(self):
        tx.atomic_write(self.root, {"generation": 1})

        with patch.object(
            tx.os, "replace",
            side_effect=OSError("simulated failure"),
        ):
            with self.assertRaises(OSError):
                tx.atomic_write(self.root, {"generation": 2})

        self.assertEqual(
            json.loads(
                (self.root / "active-selection.json").read_bytes()
            ),
            {"generation": 1},
        )

        self.assertEqual(
            list(self.root.glob(".selection-*")), []
        )

    def test_reject_root_execution(self):
        with patch.object(tx.os, "getuid", return_value=0):
            with self.assertRaises(ValueError):
                tx.transaction(
                    "apply", "missing", self.root, self.root
                )

    def test_reject_unknown_operation(self):
        with patch.object(tx.os, "getuid", return_value=1000):
            with self.assertRaises(ValueError):
                tx.transaction(
                    "deploy", "missing", self.root, self.root
                )

    def test_reject_public_state_directory(self):
        self.root.chmod(0o755)

        with patch.object(tx, "admit") as admit:
            with self.assertRaises(ValueError):
                tx.transaction(
                    "apply", "missing", self.root, self.root
                )
            admit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
