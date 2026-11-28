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


if __name__ == '__main__':
    unittest.main()
