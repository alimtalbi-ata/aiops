"""Real private archive + resolver contract; Worker and comparison fixtures."""
from copy import deepcopy
import unittest

from collector_archived_rearm import archived_readers, worker_action
from collector_admission_fence import FenceRejected
from collector_receipt import digest


class ArchivedReaderTests(unittest.TestCase):
    def setUp(self):
        # Reuse the existing independently validated admission fixture, without
        # importing its TestCase into this module's test discovery namespace.
        import test_collector_admission_archive as fixtures
        fixture = fixtures.AdmissionArchiveTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.save()
        self.archive, self.binding = fixture.archive, fixture.binding
        self.response, self.path = fixture.response, fixture.path
        self.run = self.binding['run_id']
        self.comparison = 'RUN-0000000000000002'
        action = {'receipt_id':'ACT-'+'b'*32, 'classification':'SYNTHETIC_LAB_ACTION_RECEIPT',
                  'status':'SIMULATED','production_authorized':False,'executed_on_host':False,
                  'operational_decision':'DENY','binding':{'run_id':self.run,'workflow_id':self.run}}
        self.envelope = {'classification':'V3_E17_WORKER_RECEIPT_READBACK',
                         'run_id':self.run,'action_receipt':action,'action_receipt_sha256':digest(action),
                         'history_events':11,'activities_completed':1,'operational_decision':'DENY',
                         'production_authorized':False,'core_business_stages_qualified':False}
        self.calls = []
        self.permitted = True

    def worker(self, run):
        self.calls.append(run)
        return self.envelope

    def readers(self, select=None):
        return archived_readers(self.archive,
            select_comparison=select or (lambda binding, action:self.comparison),
            read_worker_receipt=self.worker, maintenance_permitted=lambda:self.permitted)

    def test_exact_archive_worker_and_repeat_readback(self):
        resolve, read = self.readers()
        result = resolve(self.binding)
        self.assertEqual(result['admission_response'],self.response)
        self.assertEqual(result['comparison_run_id'],self.comparison)
        self.assertEqual(result['action_receipt_sha256'],self.envelope['action_receipt_sha256'])
        for _ in range(2):
            self.assertEqual(read(result['action_receipt_id']),self.envelope['action_receipt'])
        self.assertEqual(self.calls,[self.run]*3)
        with self.assertRaises(FenceRejected):
            resolve(self.binding)

    def test_wrong_binding_before_worker_read(self):
        resolve, _ = self.readers()
        with self.assertRaises(FenceRejected):
            resolve(dict(self.binding,generation=1))
        self.assertEqual(self.calls,[])

    def test_changed_worker_or_archive_refused(self):
        for fault in ('worker','archive'):
            with self.subTest(fault=fault):
                original = deepcopy(self.envelope)
                raw = self.path.read_bytes()
                resolve, read = self.readers()
                result = resolve(self.binding)
                try:
                    if fault == 'worker':
                        self.envelope['history_events'] += 1
                    else:
                        self.path.write_bytes(b'{')
                    with self.assertRaises(ValueError):
                        read(result['action_receipt_id'])
                finally:
                    self.envelope = original
                    self.path.write_bytes(raw)

    def test_worker_envelope_rejects_identity_digest_and_effects(self):
        original = deepcopy(self.envelope)
        for key,value in (('run_id',self.comparison),('action_receipt_sha256','0'*64),
                          ('activities_completed',True),('production_authorized',True),
                          ('operational_decision','ALLOW'),('history_events',0),
                          ('history_events',1),('history_events',4),('history_events',65),
                          ('history_events',True),('history_events',5.0)):
            self.envelope = dict(original,**{key:value})
            with self.subTest(key=key),self.assertRaises(FenceRejected):
                worker_action(self.worker,self.run)

    def test_worker_history_bounds_accept_exact_limits(self):
        for count in (5, 11, 64):
            self.envelope['history_events'] = count
            with self.subTest(count=count):
                self.assertEqual(worker_action(self.worker, self.run), self.envelope)

    def test_lock_loss_and_wrong_action_refused(self):
        resolve, read = self.readers()
        with self.assertRaises(FenceRejected):
            read('ACT-'+'b'*32)
        result = resolve(self.binding)
        with self.assertRaises(FenceRejected):
            read('ACT-'+'0'*32)
        self.permitted = False
        with self.assertRaises(FenceRejected):
            read(result['action_receipt_id'])
        self.assertEqual(self.calls,[self.run])

    def test_comparison_selection_detached_and_same_run_rejected(self):
        def select(binding,action):
            binding['scope'].clear()
            action['receipt_id']='invalid'
            return self.comparison
        resolve, read = self.readers(select)
        result = resolve(self.binding)
        self.assertEqual(read(result['action_receipt_id']),self.envelope['action_receipt'])
        resolve, _ = self.readers(lambda binding,action:self.run)
        with self.assertRaises(FenceRejected):
            resolve(self.binding)


class LabRearmCompositionTests(unittest.TestCase):
    def setUp(self):
        from contextlib import nullcontext
        from collector_admission_archive import AdmissionArchive
        import test_collector_rearm_verify as fixtures
        from pathlib import Path
        self.f = fixtures.RearmVerifyTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        root = Path(self.f.a.execute('PRAGMA database_list').fetchone()[2]).parent / 'archive'
        root.mkdir(mode=0o700)
        self.archive = AdmissionArchive(root)
        identity = self.f.identity
        self.binding = {'scope': list(identity.scope), 'generation': identity.generation,
                        'episode': identity.episode, 'batch': identity.batch,
                        'run_id': fixtures.RUN, 'receipt_sha256': self.f.receipt_hash}
        self.archive.save_verified(self.binding, self.f.response,
            read_context=lambda rid: deepcopy(self.f.contexts[rid]))
        self.permitted = True
        self.guard = {'scope': identity.scope, 'authority': lambda: nullcontext(self.f.a),
                      'witness': lambda: nullcontext(self.f.w),
                      'restore_permitted': lambda: self.permitted,
                      'admission_archive': self.archive}
        self.envelope = {'classification': 'V3_E17_WORKER_RECEIPT_READBACK',
                         'run_id': fixtures.RUN, 'action_receipt': self.f.action,
                         'action_receipt_sha256': digest(self.f.action),
                         'history_events': 11, 'activities_completed': 1,
                         'operational_decision': 'DENY', 'production_authorized': False,
                         'core_business_stages_qualified': False}
        self.args = dict(guard=self.guard, archive=self.archive, core_port=18001,
                         core_token='x'*64, twin_port=18002, evidence_port=18003)
        self.archive.save_comparison(self.binding, self.f.action, fixtures.AFTER)

    def call(self, **overrides):
        from collector_archived_rearm import rearm_lab_measurement
        return rearm_lab_measurement(self.f.identity, **(self.args | overrides))

    def test_lab_composition_reuses_verify_with_scoped_readers(self):
        from unittest.mock import patch
        def context(core_port, token, rid, twin_port, evidence_port, node, *, include_signals):
            self.assertEqual((core_port, token, twin_port, evidence_port, node, include_signals),
                             (18001, 'x'*64, 18002, 18003, self.f.identity.scope[1], True))
            self.assertEqual(self.f.state(), ((0, 'COMMITTED'), 'BUSY'))
            return deepcopy(self.f.contexts[rid])
        with patch('lab_context.dynamic_context', side_effect=context) as read, \
             patch('e17_readback.read_worker_receipt', return_value=self.envelope) as worker:
            self.assertEqual(self.call()['generation'], 1)
            self.assertGreaterEqual(read.call_count, 4)
            self.assertGreaterEqual(worker.call_count, 3)
            for args in worker.call_args_list:
                self.assertEqual(args.args, (18001, 'x'*64, self.binding['run_id']))
        self.assertEqual(self.f.state(), ((1, 'ARMED'), 'READY'))

    def test_persisted_selection_restart_conflict_and_worker_binding(self):
        from collector_admission_archive import AdmissionArchive
        import test_collector_rearm_verify as fixtures
        reopened = AdmissionArchive(self.archive.root)
        self.assertEqual(reopened.select_comparison(self.binding, self.f.action), fixtures.AFTER)
        with self.assertRaises(FileExistsError):
            reopened.save_comparison(self.binding, self.f.action, 'RUN-00000000000000FF')
        changed = deepcopy(self.f.action)
        changed['completed_at'] = '2026-01-01T00:00:00Z'
        with self.assertRaises(FenceRejected):
            reopened.select_comparison(self.binding, changed)
        self.assertEqual(reopened.select_comparison(self.binding, self.f.action), fixtures.AFTER)

    def test_failed_comparison_sync_requires_both_syncs_on_read(self):
        import os
        import stat
        from unittest.mock import patch
        import test_collector_rearm_verify as fixtures
        from collector_admission_archive import AdmissionArchive
        path = self.archive.root / ('comparison-' + self.binding['receipt_sha256'] + '.json')
        real_sync = os.fsync
        for kind in ('file', 'directory'):
            with self.subTest(kind=kind):
                path.unlink()
                def fail(fd):
                    actual = 'directory' if stat.S_ISDIR(os.fstat(fd).st_mode) else 'file'
                    if actual == kind:
                        raise OSError('injected comparison sync failure')
                    real_sync(fd)
                with patch('collector_admission_archive.os.fsync', side_effect=fail):
                    with self.assertRaises(OSError):
                        self.archive.save_comparison(self.binding, self.f.action, fixtures.AFTER)
                    original = path.read_bytes()
                    reopened = AdmissionArchive(self.archive.root)
                    with self.assertRaises(OSError):
                        reopened.select_comparison(self.binding, self.f.action)
                calls = []
                def trace(fd):
                    calls.append('directory' if stat.S_ISDIR(os.fstat(fd).st_mode) else 'file')
                    real_sync(fd)
                with patch('collector_admission_archive.os.fsync', side_effect=trace):
                    self.assertEqual(reopened.select_comparison(self.binding, self.f.action), fixtures.AFTER)
                self.assertEqual(calls, ['file', 'directory'])
                self.assertEqual(path.read_bytes(), original)

    def test_selection_rewritten_during_directory_sync_is_refused(self):
        import json
        import os
        import stat
        from unittest.mock import patch
        from collector_admission_archive import canonical
        path = self.archive.root / ('comparison-' + self.binding['receipt_sha256'] + '.json')
        raw = path.read_bytes()
        record = json.loads(raw)
        record['comparison_run_id'] = 'RUN-00000000000000FF'
        real_sync = os.fsync

        def mutate(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                path.write_bytes(canonical(record))
            real_sync(fd)

        with patch('collector_admission_archive.os.fsync', side_effect=mutate):
            with self.assertRaises(FenceRejected):
                self.archive.select_comparison(self.binding, self.f.action)
        path.write_bytes(raw)

    def test_selection_changed_under_busy_blocks_rearm(self):
        import json
        from unittest.mock import patch
        from authority_restore_guard_candidate import RestoreBlocked
        from collector_admission_archive import canonical
        path = self.archive.root / ('comparison-' + self.binding['receipt_sha256'] + '.json')
        calls = []
        def worker(*args):
            self.assertEqual(self.f.state(), ((0, 'COMMITTED'), 'BUSY'))
            calls.append(args)
            if len(calls) == 2:
                record = json.loads(path.read_bytes())
                record['comparison_run_id'] = 'RUN-00000000000000FF'
                path.write_bytes(canonical(record))
            return self.envelope
        def context(core_port, token, rid, twin_port, evidence_port, node, *, include_signals):
            return deepcopy(self.f.contexts[rid])
        with patch('lab_context.dynamic_context', side_effect=context), \
             patch('e17_readback.read_worker_receipt', side_effect=worker):
            with self.assertRaises(FenceRejected):
                self.call()
            self.assertEqual(self.f.state(), ((0, 'COMMITTED'), 'BUSY'))
            with self.assertRaises(RestoreBlocked):
                self.call()
        self.assertEqual(len(calls), 2)

    def test_missing_selection_blocks_rearm_without_context(self):
        from unittest.mock import patch
        from authority_restore_guard_candidate import RestoreBlocked
        path = self.archive.root / ('comparison-' + self.binding['receipt_sha256'] + '.json')
        path.unlink()
        with patch('e17_readback.read_worker_receipt', return_value=self.envelope) as worker, \
             patch('lab_context.dynamic_context') as context:
            with self.assertRaises(FileNotFoundError):
                self.call()
            self.assertEqual(self.f.state(), ((0, 'COMMITTED'), 'BUSY'))
            with self.assertRaises(RestoreBlocked):
                self.call()
            worker.assert_called_once()
            context.assert_not_called()

    def test_invalid_configuration_precedes_busy_and_read(self):
        from unittest.mock import patch
        with patch('e17_readback.read_worker_receipt') as worker, \
             patch('lab_context.dynamic_context') as context:
            for overrides in ({'core_port': 7777}, {'twin_port': 18001},
                              {'core_token': 'bad'}, {'archive': None}):
                with self.subTest(overrides=list(overrides)), self.assertRaises(FenceRejected):
                    self.call(**overrides)
            self.permitted = False
            with self.assertRaises(FenceRejected):
                self.call()
            worker.assert_not_called()
            context.assert_not_called()
        self.assertEqual(self.f.state(), ((0, 'COMMITTED'), 'READY'))

    def test_worker_unavailable_latches_without_context_or_retry(self):
        from unittest.mock import patch
        from authority_restore_guard_candidate import RestoreBlocked
        with patch('e17_readback.read_worker_receipt', side_effect=ValueError('unavailable')) as worker, \
             patch('lab_context.dynamic_context') as context:
            with self.assertRaises(ValueError):
                self.call()
            self.assertEqual(self.f.state(), ((0, 'COMMITTED'), 'BUSY'))
            with self.assertRaises(RestoreBlocked):
                self.call()
            worker.assert_called_once()
            context.assert_not_called()



if __name__ == '__main__':
    unittest.main()
