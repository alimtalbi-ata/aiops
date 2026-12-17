"""Unit tests for the read-only delta planner; no Docker or network."""
import unittest
from unittest.mock import patch
from pathlib import Path
import gamma_v2_upgrade_plan as planner

class UpgradePlanTests(unittest.TestCase):
    def inventories(self):
        names = planner.CHANGED_ACTIVE | {f"other-{i}" for i in range(17)}
        old = {n: {"manifest_digest": "old-" + n} for n in names}
        new = {n: dict(row) for n, row in old.items()}
        for n in planner.CHANGED_ACTIVE:
            new[n]["manifest_digest"] = "new-" + n
        return old, new

    def run_plan(self, old, new):
        with patch.object(planner, "admitted", side_effect=[("old", old), ("new", new)]):
            return planner.plan(Path("current"), Path("target"))

    def test_delta_never_authorizes_migration(self):
        old, new = self.inventories()
        result = self.run_plan(old, new)
        self.assertEqual(set(result["changed"]), planner.CHANGED_ACTIVE)
        self.assertEqual(len(result["unchanged"]), 17)
        for key in ("migration_authorized", "runtime_qualified", "production_authorized"):
            self.assertIs(result[key], False)

    def test_missing_image_rejected(self):
        old, new = self.inventories()
        del new["core"]
        with self.assertRaises(ValueError):
            self.run_plan(old, new)

    def test_missing_expected_delta_rejected(self):
        old, new = self.inventories()
        new["gamma"] = old["gamma"]
        with self.assertRaises(ValueError):
            self.run_plan(old, new)

    def test_admission_failure_propagates(self):
        with patch.object(planner, "admitted", side_effect=ValueError("bad signature")):
            with self.assertRaisesRegex(ValueError, "bad signature"):
                planner.plan(Path("current"), Path("target"))

if __name__ == "__main__":
    unittest.main()
