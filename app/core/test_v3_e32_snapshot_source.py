from dataclasses import replace
import unittest
from unittest.mock import Mock, patch

from core import v3_e32_snapshot_source as source
from core.test_v3_e32_reconcile import fixture
from core.v3_e32_run_source import CanonicalRun
from core.v3_e32_select import ReceiptSet, select_reconciliation


class NativeComposition(unittest.TestCase):
    def setUp(self):
        r, j, c, o = fixture()
        self.pin = source.Installation("11111111-2222-4444-8888-111111111111", j["source_sha"])
        self.run = CanonicalRun(r["run_id"], r["incident_id"], r["version"], "b" * 64)
        self.receipts = source.ProducerReadback(
            self.pin, self.run.run_id, self.run.incident_id, self.run.batch_sha256,
            (ReceiptSet(j, {**c, "canonical_batch_sha256": self.run.batch_sha256}, o),))
        self.attest = Mock(return_value=self.pin)
        self.acquire = Mock(return_value=self.receipts)

    def bind(self, **args):
        return source.bind_snapshot_source(**({
            "installation": self.pin, "run_id": self.run.run_id,
            "incident_id": self.run.incident_id, "attest": self.attest,
            "acquire": self.acquire,
        } | args))

    def test_registered_source_passes_existing_selector_once(self):
        callback = self.bind()
        with patch.object(source, "read_canonical_run", return_value=self.run) as read:
            plan, received = select_reconciliation(self.run.run_id,
               installation_id=self.pin.daemon_id, source_sha=self.pin.source_sha, read_snapshot=callback)
        self.assertEqual(plan["canonical_batch_sha256"], self.run.batch_sha256)
        self.assertEqual(plan["transitions"], ["RUNNING", "RESOLVED"])
        self.assertFalse(plan["core_write_performed"])
        self.assertEqual(received, self.receipts.candidates[0])
        self.assertIsNot(received.joined, self.receipts.candidates[0].joined)
        read.assert_called_once_with(self.run.run_id, self.run.incident_id)
        self.acquire.assert_called_once_with(self.run)
        self.assertEqual(self.attest.call_count, 2)

    def test_missing_native_capability_and_unbound_job(self):
        with self.assertRaises(ValueError):
            self.bind(acquire=None)
        with patch.object(source, "read_canonical_run") as read:
            with self.assertRaises(ValueError):
                self.bind()("RUN-" + "0" * 16)
        read.assert_not_called()
        self.attest.assert_not_called()
        self.acquire.assert_not_called()

    def test_wrong_initial_installation_does_not_read(self):
        self.attest.return_value = replace(self.pin, source_sha="c" * 40)
        with patch.object(source, "read_canonical_run") as read:
            with self.assertRaisesRegex(ValueError, "foreign E32 installation"):
                self.bind()(self.run.run_id)
        read.assert_not_called()
        self.acquire.assert_not_called()

    def test_changed_installation_refused_after_acquisition(self):
        self.attest.side_effect = [self.pin, replace(self.pin, source_sha="c" * 40)]
        with patch.object(source, "read_canonical_run", return_value=self.run):
            with self.assertRaisesRegex(ValueError, "changed during"):
                self.bind()(self.run.run_id)
        self.acquire.assert_called_once()

    def test_correct_envelope_never_substitutes_for_the_evidence_batch_proof(self):
        candidate = self.receipts.candidates[0]
        for field in (None, "b" * 63 + "c", 1):
            canonical = dict(candidate.canonical)
            if field is None:
                del canonical["canonical_batch_sha256"]
            else:
                canonical["canonical_batch_sha256"] = field
            self.acquire.return_value = replace(self.receipts, candidates=(
                replace(candidate, canonical=canonical),))
            with self.subTest(field=field), patch.object(source, "read_canonical_run", return_value=self.run):
                with self.assertRaisesRegex(ValueError, "Evidence batch proof"):
                    self.bind()(self.run.run_id)

    def test_invalid_native_batch_is_refused_before_acquisition(self):
        with patch.object(source, "read_canonical_run", return_value=replace(self.run, batch_sha256="b")):
            with self.assertRaisesRegex(ValueError, "native Run/incident batch"):
                self.bind()(self.run.run_id)
        self.acquire.assert_not_called()

    def test_fails_closed_for_wrong_or_ambiguous_acquisition(self):
        for result in ({"candidates": self.receipts.candidates},
                       replace(self.receipts, incident_id="INC-CI-INGEST-" + "c"*32),
                       replace(self.receipts, batch_sha256="c"*64),
                       replace(self.receipts, run_id="RUN-" + "0"*16),
                       replace(self.receipts, candidates=()),
                       replace(self.receipts, candidates=self.receipts.candidates * 2)):
            with self.subTest(result=type(result)):
                self.acquire.return_value = result
                with patch.object(source, "read_canonical_run", return_value=self.run):
                    with self.assertRaises(ValueError):
                        self.bind()(self.run.run_id)


if __name__ == "__main__":
    unittest.main()
