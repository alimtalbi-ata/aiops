"""Independent historical E29 input-pinning tests; no model/Worker calls.

This test is intentionally run ONLY in the CI job that downloads the real
GitHub Actions ZIP. The job must set AIOPS_E28_ARTIFACT_ZIP and fail if absent.
"""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
import zipfile

from e29_dns_replay_benchmark import (
    HISTORICAL_CANONICAL_SHA256, HISTORICAL_DIAGNOSTIC_SHA256,
    HISTORICAL_INCIDENT_ID, HISTORICAL_RUN_ID, canonical_hash, load_source,
)


class HistoricalDNSFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = os.environ.get('AIOPS_E28_ARTIFACT_ZIP')
        if not path or not Path(path).is_file():
            raise AssertionError('real E28 ZIP required; never fall back to synthetic')
        with zipfile.ZipFile(path) as archive:
            cls.original = archive.read('dns-model-review.json')
        cls.source = json.loads(cls.original)

    def load(self, raw):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'dns.json'
            source.write_bytes(raw)
            return load_source(source)

    def test_pinned_historical_source_passes(self):
        obj = self.load(self.original)
        self.assertEqual(obj['diagnostic']['run_id'], HISTORICAL_RUN_ID)
        self.assertEqual(obj['diagnostic']['incident_id'], HISTORICAL_INCIDENT_ID)
        self.assertEqual(obj['diagnostic']['diagnostic_sha256'], HISTORICAL_DIAGNOSTIC_SHA256)
        self.assertEqual(canonical_hash(obj), HISTORICAL_CANONICAL_SHA256)
        self.assertEqual(obj['worker_executions'], 0)

    def test_repackaged_equivalent_json_passes(self):
        self.assertEqual(self.load(json.dumps(self.source, indent=2).encode()), self.source)

    def test_edited_incident_even_with_digest_change_rejected(self):
        forged = copy.deepcopy(self.source)
        forged['diagnostic']['incident_id'] = 'INC-CI-INGEST-' + '0'*32
        forged['diagnostic']['diagnostic_sha256'] = canonical_hash({
            k: v for k, v in forged['diagnostic'].items() if k != 'diagnostic_sha256'})
        with self.assertRaisesRegex(ValueError, 'historical source fingerprint'):
            self.load(json.dumps(forged).encode())

    def test_edited_review_and_rehashed_receipt_rejected(self):
        forged = copy.deepcopy(self.source)
        forged['review']['state'] = 'CANDIDATE_ONLY'
        forged['review']['review_sha256'] = canonical_hash({
            k: v for k, v in forged['review'].items() if k != 'review_sha256'})
        with self.assertRaisesRegex(ValueError, 'historical source fingerprint'):
            self.load(json.dumps(forged).encode())

    def test_source_with_claimed_worker_execution_rejected(self):
        forged = copy.deepcopy(self.source)
        forged['worker_executions'] = 1
        with self.assertRaisesRegex(ValueError, 'historical source involved actions'):
            self.load(json.dumps(forged).encode())

    def test_incomplete_json_rejected(self):
        with self.assertRaisesRegex(ValueError, 'invalid JSON'):
            self.load(self.original[:23])

    def test_large_source_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'bounded input exceeded'):
            self.load(b' ' * (1024*1024+1))


if __name__ == '__main__':
    unittest.main()
