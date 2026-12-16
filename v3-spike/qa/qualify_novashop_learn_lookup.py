"""Explicit archive integration tests. No network, new model calls or interventions."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from novashop_learn_lookup import RetainedLearn, NOVASHOP, NOVASHOP_REDIS
from rag_model_advisory import wire_projection


class RetainedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = RetainedLearn(cls.s3, cls.redis)
        cls.rows = cls.catalog.index()
        cls.future = [{"occurred_at": "2027-01-15T00:00:00Z"}]
        cls.hypothetical = ["RUN-0000000000000000"]

    def test_four_runs_two_cases(self):
        self.assertEqual({row["scope"] for row in self.rows}, {NOVASHOP, NOVASHOP_REDIS})
        self.assertEqual(len({row["case_id"] for row in self.rows}), 2)
        for row in self.rows:
            for field in ("source_run_id", "comparison_run_id"):
                self.assertEqual(self.catalog.by_run(row[field]), row)
            self.assertNotIn("measurements", row)
            self.assertFalse(row["observed_evidence"])
            self.assertFalse(row["action_authorized"])
            self.assertEqual(row["operational_decision"], "DENY")
        self.assertIsNone(self.catalog.by_run(self.hypothetical[0]))
        with self.assertRaises(ValueError):
            self.catalog.by_run("bad")

    def test_no_self_reference_or_future_leak(self):
        for row in self.rows:
            scope = row["scope"]
            for field in ("source_run_id", "comparison_run_id"):
                self.assertEqual(self.catalog.lookup(scope, [row[field]], self.future), [])
            earlier = [{"occurred_at": "2026-01-01T00:00:00Z"}]
            self.assertEqual(self.catalog.lookup(scope, self.hypothetical, self.future+earlier), [])
            with self.assertRaises(ValueError):
                self.catalog.lookup(scope, "RUN-0000000000000000", self.future)
        self.assertEqual(self.catalog.lookup("NODE-CI-ENT-NOVASHOP-POSTGRES", self.hypothetical, self.future), [])

    def test_rag_wire_separates_resources(self):
        candidates = []
        for i, row in enumerate(self.rows):
            scope = row["scope"]
            ref, = self.catalog.lookup(scope, self.hypothetical, self.future)
            self.assertEqual(ref["reference_id"], row["case_id"])
            self.assertEqual(ref["sha256"], row["case_sha256"])
            candidates.append(dict(candidate_id=str(i), temporal_order="UNKNOWN",
                dependent_resource="SYNTHETIC", dependency_resource=scope,
                evidence_ids=["EVD-" + str(i)*16], reference_context=[ref]))
        wire, maps, _ = wire_projection({"candidates": candidates})
        self.assertEqual(set(maps["reference_ids"].values()), {"R001", "R002"})
        self.assertFalse(wire["production_authorized"])
        for c in wire["candidates"]:
            ref, = c["reference_context"]
            self.assertEqual(ref["resource"], c["dependency_resource"])
            self.assertFalse(ref["observed_evidence"])
            self.assertNotIn(ref["citation_id"], c["evidence_ids"])
        self.assertNotIn("LEARN-", str(wire))
        self.assertNotIn("RUN-", str(wire))

    def test_changed_copy_rejected_after_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp)/"s3"
            shutil.copytree(self.s3, copy)
            catalog = RetainedLearn(copy, self.redis)
            (copy/"e34.sqlite3").write_bytes(b"tampered test copy")
            with self.assertRaises(ValueError):
                catalog.lookup(NOVASHOP, self.hypothetical, self.future)
            with self.assertRaises(ValueError):
                RetainedLearn(copy, self.redis)


if __name__ == "__main__":
    RetainedTests.s3, RetainedTests.redis = map(Path, sys.argv[1:])
    unittest.main(argv=[sys.argv[0]], verbosity=2)
