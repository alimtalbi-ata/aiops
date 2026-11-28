"""File-backed archive with existing synthetic publication/readback fixtures."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from collector_admission_archive import AdmissionArchive, MAX_BYTES
from collector_admission_fence import FenceRejected
from collector_receipt import digest
from continuous_collector import batch
from test_collector_transition import response_for, persisted_fixture


class AdmissionArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        rows = batch({'at': '2026-11-28T00:00:00Z', 'median': 10, 'samples': [10]*5},
                     {'at': '2026-11-28T00:00:04Z', 'median': 100, 'samples': [100]*5})
        self.response = response_for(rows)
        self.context = persisted_fixture(rows)
        self.binding = {'scope': ['synthetic-demo', 'NODE-CI-ROOT', 'COLLECTOR-one'],
                        'generation': 0, 'episode': rows[0]['id'][:32],
                        'batch': self.response['admission']['batch_sha256'],
                        'run_id': self.response['publication']['core']['run']['run_id'],
                        'receipt_sha256': digest(self.response)}
        self.path = self.root / (self.binding['receipt_sha256'] + '.json')
        self.archive = AdmissionArchive(self.root)

    def save(self):
        return self.archive.save_verified(self.binding, self.response,
                                          read_context=lambda _: deepcopy(self.context))

    def test_restart_and_idempotent_archive_only(self):
        self.assertEqual(self.save(), self.binding['receipt_sha256'])
        original = self.path.read_bytes()
        self.assertEqual(self.save(), self.binding['receipt_sha256'])
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(AdmissionArchive(self.root).load(self.binding), self.response)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_wrong_binding(self):
        self.save()
        for key, value in (('generation', 1), ('episode', 'e'*32), ('batch', 'b'*64),
                           ('run_id', 'RUN-0000000000000002'),
                           ('scope', ['synthetic-demo', 'NODE-CI-ROOT', 'COLLECTOR-two'])):
            with self.subTest(key=key), self.assertRaises(FenceRejected):
                self.archive.load(dict(self.binding, **{key: value}))

    def test_missing_and_partial_fail_closed(self):
        with self.assertRaises(FileNotFoundError):
            self.archive.load(self.binding)
        self.path.write_bytes(b'{')
        self.path.chmod(0o600)
        with self.assertRaises(ValueError):
            self.save()
        self.assertEqual(self.path.read_bytes(), b'{')

    def test_unverified_readback_never_writes(self):
        self.context[1]['verified_signals'][0]['signal']['event_id'] = 'wrong'
        with self.assertRaises(ValueError):
            self.save()
        self.assertFalse(self.path.exists())

    def test_tampered_receipt_refused(self):
        self.save()
        raw = self.path.read_bytes()
        self.path.write_bytes(raw.replace(b'"admitted":true', b'"admitted":false'))
        with self.assertRaises(ValueError):
            self.archive.load(self.binding)

    def test_symlink_and_oversize_refused(self):
        other = self.root / 'other'
        other.write_bytes(b'x')
        other.chmod(0o600)
        self.path.symlink_to(other)
        with self.assertRaises(ValueError):
            self.archive.load(self.binding)
        self.path.unlink()
        self.path.write_bytes(b'x' * (MAX_BYTES + 1))
        self.path.chmod(0o600)
        with self.assertRaises(ValueError):
            self.archive.load(self.binding)


if __name__ == '__main__':
    unittest.main()
