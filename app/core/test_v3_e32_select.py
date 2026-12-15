from dataclasses import replace
import unittest

from core.test_v3_e32_reconcile import fixture
from core.v3_e32_select import ReceiptSet, Snapshot, select_reconciliation

INSTALL = "12345678-2222-3333-4444-123456789abc"
OTHER = "abcdef12-2222-3333-4444-123456789abc"
SOURCE = "a" * 40


class SelectionTest(unittest.TestCase):
    def setUp(self):
        run, joined, canonical, owner = fixture()
        self.snapshot = Snapshot(INSTALL, run, run["incident_id"], "v3-synthetic-ingestion", True,
                                 {"classification": "SYNTHETIC_INGESTION", "batch_sha256": "b" * 64},
                                 (ReceiptSet(joined, canonical, owner),))
        self.seen = []

    def read(self, rid):
        self.seen.append(rid)
        return self.snapshot

    def select(self, **kw):
        opts = {"installation_id": INSTALL, "source_sha": SOURCE, "read_snapshot": self.read, **kw}
        return select_reconciliation(self.snapshot.run["run_id"], **opts)

    def test_selects_independently_verified_success_and_reads_once(self):
        result, selected = self.select()
        self.assertEqual(self.seen, [result["run_id"]])
        self.assertEqual(result["transitions"], ["RUNNING", "RESOLVED"])
        self.assertIsNot(selected.joined, self.snapshot.candidates[0].joined)
        self.assertFalse(result["core_write_performed"])
        self.assertEqual(result["canonical_batch_sha256"], "b" * 64)

    def test_selects_physical_nonrecovery_without_action(self):
        _, *parts = fixture("NOT_RECOVERED")
        self.snapshot = replace(self.snapshot, candidates=(ReceiptSet(*parts),))
        result, _ = self.select()
        self.assertEqual(result["transitions"], ["RUNNING", "BLOCKED"])
        self.assertFalse(result["action_authorized"])

    def test_disabled_without_provider(self):
        with self.assertRaisesRegex(ValueError, "source unavailable"):
            self.select(read_snapshot=None)
        self.assertEqual(self.seen, [])

    def test_rejects_missing_or_ambiguous_sets(self):
        original = self.snapshot.candidates
        for items in ((), original + original):
            with self.subTest(items=len(items)), self.assertRaisesRegex(ValueError, "ambiguous"):
                self.snapshot = replace(self.snapshot, candidates=items)
                self.select()

    def test_rejects_foreign_installation(self):
        with self.assertRaisesRegex(ValueError, "foreign or missing"):
            self.select(installation_id=OTHER)

    def test_rejects_unqualified_scope(self):
        self.snapshot = replace(self.snapshot, incident_payload={**self.snapshot.incident_payload,
                                                                 "tenant": "synthetic-demo"})
        with self.assertRaisesRegex(ValueError, "scope"):
            self.select()

    def test_rejects_foreign_run_from_provider(self):
        with self.assertRaisesRegex(ValueError, "canonical E32 source"):
            select_reconciliation("RUN-" + "B" * 16, installation_id=INSTALL,
                                  source_sha=SOURCE, read_snapshot=self.read)

    def test_rejects_foreign_source(self):
        with self.assertRaisesRegex(ValueError, "receipt source"):
            self.select(source_sha="b" * 40)

    def test_rejects_inconsistent_receipt_using_existing_planner(self):
        self.snapshot.candidates[0].owner["joined_receipt_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "joined receipt mismatch"):
            self.select()
