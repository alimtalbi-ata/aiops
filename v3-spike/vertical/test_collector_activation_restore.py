"""Physical SQLite restore qualification through the actual LAB activation boundary.

All databases are temporary, same-host. The publisher and Verify reader are
fixtures, not Core/Evidence/HTTP or independent failure-domain attestations.
Never use these helpers on a deployed root.
"""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest

from authority_guard_operations_candidate import AdmissionIdentity, lookup_receipt, publish_once
from authority_restore_guard_candidate import guarded, snapshot
from collector_admission_fence import FenceRejected, rearm
from collector_lab_config import SCOPE, activation, maintenance_lock, paths, provision_new


class CollectorActivationRestoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        provision_new(self.root)
        self.control, authority_dir, witness_dir = paths(self.root)
        self.authority = authority_dir / 'authority.db'
        self.witness = witness_dir / 'witness.db'
        self.token = (self.control / 'collector.token').read_text().strip()
        self.calls = []

    def backup(self, name):
        destination = self.root / name
        with maintenance_lock(self.control):
            with closing(sqlite3.connect(self.authority)) as src, closing(sqlite3.connect(destination)) as dst:
                src.backup(dst)
                self.assertEqual(dst.execute('PRAGMA integrity_check').fetchone(), ('ok',))
            destination.chmod(0o600)
        return destination

    def replace_authority(self, backup):
        # A physical replacement only in the isolated temporary test root.
        with maintenance_lock(self.control):
            self.assertTrue(all(not Path(str(self.authority) + suffix).exists()
                                for suffix in ('-wal', '-shm', '-journal')))
            os.replace(backup, self.authority)

    def witness_state(self):
        with closing(sqlite3.connect(self.witness)) as db:
            return db.execute('SELECT state,digest,lease FROM guard WHERE id=1').fetchone()

    def digest_file(self, path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def episode(self, generation):
        identity = AdmissionIdentity(SCOPE, self.token, generation,
                                     '%032x' % (generation + 1), '%064x' % (generation + 101))
        run = 'RUN-%016X' % (10 + generation * 2)
        comparison = 'RUN-%016X' % (11 + generation * 2)
        receipt = '%064x' % (generation + 201)

        def publish_fixture(*args):
            self.calls.append(args)
            return run, receipt

        with activation(self.root) as ctx, ctx['authority']() as a, ctx['witness']() as w:
            publish_once(a, w, identity, publish_fixture)
            binding = dict(scope=list(SCOPE), generation=generation,
                           episode=identity.episode, batch=identity.batch,
                           run_id=run, receipt_sha256=receipt)

            def verify_fixture(*args):
                self.assertEqual(args, (SCOPE, generation, identity.episode, identity.batch, run, receipt))
                return dict(admission_binding=binding, classification='SYNTHETIC_LAB_VERIFY',
                            status='RECOVERED', original_run_id=run, comparison_run_id=comparison,
                            production_authorized=False, operational_decision='DENY',
                            causality_established=False,
                            recovery_observed_at=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))

            with guarded(a, w):
                self.assertEqual(rearm(a, SCOPE, self.token, generation, identity.episode,
                                       identity.batch, read_verified_recovery=verify_fixture), generation + 1)
            history = lookup_receipt(a, w, identity)
            self.assertEqual(history['comparison_run_id'], comparison)
        return identity, history

    def assert_activation_blocked(self):
        before = self.witness_state()
        digest = self.digest_file(self.witness)
        calls = list(self.calls)
        with self.assertRaises(ValueError):
            with activation(self.root):
                self.fail('unexpected activation after unsafe authority restore')
        self.assertEqual(self.witness_state(), before)
        self.assertEqual(self.digest_file(self.witness), digest)
        self.assertEqual(self.calls, calls)

    def test_pre_campaign_backup_cannot_activate_with_current_witness(self):
        old = self.backup('generation-0.db')
        self.episode(0)
        self.episode(1)
        self.replace_authority(old)
        self.assert_activation_blocked()

    def test_intermediate_backup_cannot_activate_with_current_witness(self):
        self.episode(0)
        old = self.backup('generation-1.db')
        self.episode(1)
        self.replace_authority(old)
        self.assert_activation_blocked()

    def test_exact_current_backup_reopens_and_preserves_history_without_publication(self):
        first, second = self.episode(0), self.episode(1)
        current = self.backup('generation-2.db')
        witness_before = self.witness_state()
        witness_bytes = self.digest_file(self.witness)
        before_inode = self.authority.stat().st_ino
        self.replace_authority(current)
        self.assertNotEqual(self.authority.stat().st_ino, before_inode)
        with activation(self.root) as ctx, ctx['authority']() as a, ctx['witness']() as w:
            self.assertEqual(snapshot(a), witness_before[1])
            self.assertEqual(a.execute('SELECT generation,state FROM collector_fence').fetchone(), (2, 'ARMED'))
            for identity, expected in (first, second):
                self.assertEqual(lookup_receipt(a, w, identity), expected)
                with self.assertRaises(FenceRejected):
                    publish_once(a, w, identity, lambda *args: self.fail('stale publication'))
            self.assertEqual(a.execute('SELECT COUNT(*) FROM collector_history').fetchone(), (2,))
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.witness_state(), witness_before)
        self.assertEqual(self.digest_file(self.witness), witness_bytes)

    def test_active_boundary_excludes_maintenance(self):
        with activation(self.root):
            with self.assertRaises(BlockingIOError):
                with maintenance_lock(self.control):
                    self.fail('maintenance must not overlap activation')

    def test_busy_witness_blocks_restored_current_authority(self):
        current = self.backup('before-uncertainty.db')
        with activation(self.root) as ctx, ctx['authority']() as a, ctx['witness']() as w:
            with self.assertRaises(RuntimeError):
                with guarded(a, w):
                    raise RuntimeError('uncertain outcome fixture')
        self.assertEqual(self.witness_state()[0], 'BUSY')
        self.replace_authority(current)
        self.assert_activation_blocked()


if __name__ == '__main__':
    unittest.main(verbosity=2)
