"""Two episodes on real SQLite, private archive and Verify; service readers are fixtures."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import tempfile
import unittest

from authority_guard_operations_candidate import AdmissionIdentity, lookup_receipt
from authority_restore_guard_candidate import provision_witness, snapshot, RestoreBlocked
from collector_admission_archive import AdmissionArchive
from collector_admission_fence import initialize, provision, FenceRejected
from collector_admission_service import publish_guarded
from collector_archived_rearm import rearm_archived_measurement
from collector_rearm_verify import ArchivedAdmissionRejected
from collector_receipt import digest
from continuous_collector import batch, SCOPE
from test_collector_admission_service import GraphFixture
from test_collector_transition import response_for, persisted_fixture

SLOT = ('synthetic-demo', 'NODE-CI-ROOT', 'COLLECTOR-one')
TOKEN = 'a' * 64


class ArchivedMultiepisodeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archive_root = self.root / 'archive'
        self.archive_root.mkdir(mode=0o700)
        self.a = self.connect('authority.db')
        self.w = self.connect('witness.db')
        initialize(self.a)
        provision(self.a, SLOT, TOKEN)
        provision_witness(self.a, self.w)
        self.contexts, self.actions, self.comparisons = {}, {}, {}
        self.publications, self.worker_calls = [], []

    def connect(self, name):
        db = sqlite3.connect(self.root / name)
        self.addCleanup(db.close)
        return db

    def state(self):
        return (self.a.execute('SELECT generation,state FROM collector_fence').fetchone(),
                self.w.execute('SELECT state FROM guard').fetchone()[0])

    def episode(self, generation):
        run = 'RUN-%016X' % (16 + 2 * generation)
        after = 'RUN-%016X' % (17 + 2 * generation)
        now = datetime.now(timezone.utc)
        stamp = lambda age: (now - timedelta(seconds=age)).strftime('%Y-%m-%dT%H:%M:%SZ')
        rows = batch(*[{'at':stamp(age), 'median':v, 'samples':[v]*5}
                       for age,v in ((12,10),(8,100))])
        original = persisted_fixture(rows, run_id=run)
        self.contexts[run] = original

        def publish(records):
            self.assertEqual(self.state(), ((generation,'PENDING'),'BUSY'))
            self.publications.append(run)
            return response_for(records, run_id=run)['publication']

        response = publish_guarded(self.a,self.w,scope=SLOT,authorization='Bearer '+TOKEN,
            generation=generation,rows=rows,graph=GraphFixture(),publish_records=publish,
            read_context=lambda rid:deepcopy(self.contexts[rid]),
            admission_archive=AdmissionArchive(self.archive_root))
        admission = AdmissionIdentity(SLOT,TOKEN,generation,rows[0]['id'][:32],
                                      response['admission']['batch_sha256'])
        receipt_hash = digest(response)
        reference = lookup_receipt(self.a,self.w,admission)
        self.assertEqual(reference['receipt_sha256'],receipt_hash)
        binding = {'scope':list(SLOT),'generation':generation,'episode':admission.episode,
                   'batch':admission.batch,'run_id':run,'receipt_sha256':receipt_hash}
        self.assertEqual(AdmissionArchive(self.archive_root).load(binding),response)

        refs = original[1]['evidence']
        incident = original[0]['run']['incident_id']
        action = {'receipt_id':'ACT-'+('%032x' % (generation+1)),
                  'classification':'SYNTHETIC_LAB_ACTION_RECEIPT','status':'SIMULATED',
                  'executed_on_host':False,'production_authorized':False,
                  'operational_decision':'DENY','completed_at':stamp(5),
                  'binding':{'run_id':run,'workflow_id':run,'incident_id':incident,
                      'context_sha256':digest([incident,run,sorted(refs,key=lambda x:x['evidence_id'])]),
                      'receipt_id':'HITL-'+('%032x' % (generation+1)),
                      'receipt_sha256':'d'*64,'lab_action':{'action':'RESET_LAB_HTTP_DELAY',
                      'resource':SLOT[1],'target_id':'e'*32}}}
        action_hash = digest(action)
        old = [deepcopy(row['signal']) for row in original[1]['verified_signals']]
        event = {'event_id':admission.episode+'-action','source':'event:fixture',
                 'sha256':digest([run,'action']),
                 'enterprise':dict(SCOPE,occurred_at=stamp(4),
                     message='Temporal lab action receipt '+action_hash+'; original run '+run)}
        recovery = {'event_id':admission.episode+'-recovery','source':'metric:fixture',
                    'sha256':digest([run,'recovery']),
                    'enterprise':dict(SCOPE,occurred_at=stamp(1),measurement={
                         'classification':'MEASURED_SYNTHETIC_LAB',
                         'method':'HTTP_MONOTONIC_MEDIAN_5','samples_ms':[10]*5}),
                    'observation':{'metric':'latency_ms','phase':'recovery','value':10}}
        after_rows = [{'evidence_id':after+'-'+str(i),'payload_hash':digest([after,sig]),
                       'signal':sig} for i,sig in enumerate(old+[event,recovery])]
        self.contexts[after] = (
            {'run':{'run_id':after,'incident_id':'INC-CI-INGEST-'+digest([after])[:32],
                    'mode':'DEMO'},'production_authorized':False},
            {'run_id':after,'classification':'SYNTHETIC_LAB_CONTEXT',
             'production_authorized':False,'policy':'DENY','root':SLOT[1],
             'evidence':[{k:row[k] for k in ('evidence_id','payload_hash')} for row in after_rows],
             'verified_signals':after_rows})
        self.actions[run] = {'classification':'V3_E17_WORKER_RECEIPT_READBACK',
            'run_id':run,'action_receipt':action,'action_receipt_sha256':action_hash,
            'history_events':11,'activities_completed':1,'operational_decision':'DENY',
            'production_authorized':False,'core_business_stages_qualified':False}
        self.comparisons[run] = after
        return admission,run,after,binding

    def rearm(self, admission):
        def worker(run):
            self.worker_calls.append(run)
            self.assertEqual(self.state(), ((admission.generation,'COMMITTED'),'BUSY'))
            return deepcopy(self.actions[run])
        def comparison(binding, action):
            self.assertEqual(binding['run_id'],action['binding']['run_id'])
            return self.comparisons[binding['run_id']]
        return rearm_archived_measurement(self.a,self.w,admission,
            archive=AdmissionArchive(self.archive_root),select_comparison=comparison,
            read_worker_receipt=worker,read_context=lambda rid:deepcopy(self.contexts[rid]),
            maintenance_permitted=lambda:True)

    def test_two_generations_archive_restart_and_old_replay(self):
        first,run1,after1,binding1 = self.episode(0)
        self.assertEqual(self.rearm(first)['generation'],1)
        self.a.close()
        self.w.close()
        self.a = self.connect('authority.db')
        self.w = self.connect('witness.db')
        self.assertEqual(self.state(),((1,'ARMED'),'READY'))
        second,run2,after2,binding2 = self.episode(1)
        self.assertEqual(self.rearm(second)['generation'],2)
        self.assertEqual(self.state(),((2,'ARMED'),'READY'))
        for admission,run,after,binding in ((first,run1,after1,binding1),
                                             (second,run2,after2,binding2)):
            history = lookup_receipt(self.a,self.w,admission)
            self.assertEqual(history['comparison_run_id'],after)
            self.assertEqual(history['receipt_sha256'],binding['receipt_sha256'])
            self.assertEqual(len(history['verify_sha256']),64)
            self.assertEqual(digest(AdmissionArchive(self.archive_root).load(binding)),
                             history['receipt_sha256'])
        self.assertEqual(self.a.execute('SELECT COUNT(*) FROM collector_history').fetchone()[0],2)
        self.assertEqual(len(list(self.archive_root.iterdir())),2)
        calls = list(self.worker_calls)
        before = snapshot(self.a)
        with self.assertRaisesRegex(ArchivedAdmissionRejected, '^archived admission cannot rearm
        self.assertEqual(self.worker_calls,calls)
        self.assertEqual(snapshot(self.a),before)
        self.assertEqual(self.state(),((2,'ARMED'),'READY'))
        self.assertEqual(self.publications,[run1,run2])

    def test_second_episode_not_recovered_preserves_first_history(self):
        first,run1,after1,_ = self.episode(0)
        self.rearm(first)
        prior = lookup_receipt(self.a,self.w,first)
        second,run2,after2,_ = self.episode(1)
        signal = self.contexts[after2][1]['verified_signals'][-1]['signal']
        signal['enterprise']['measurement']['samples_ms'] = [100]*5
        signal['observation']['value'] = 100
        before = snapshot(self.a)
        with self.assertRaises(FenceRejected):
            self.rearm(second)
        self.assertEqual(snapshot(self.a),before)
        self.assertEqual(self.state(),((1,'COMMITTED'),'BUSY'))
        self.assertEqual(self.a.execute('SELECT run_id,receipt FROM collector_history').fetchall(),
                         [(run1,prior['receipt_sha256'])])
        calls = list(self.worker_calls)
        with self.assertRaises(RestoreBlocked):
            self.rearm(second)
        self.assertEqual(self.worker_calls,calls)
        self.assertEqual(self.publications,[run1,run2])


if __name__ == '__main__':
    unittest.main()
):
            self.rearm(first)
        self.assertEqual(self.worker_calls,calls)
        self.assertEqual(snapshot(self.a),before)
        self.assertEqual(self.state(),((2,'ARMED'),'READY'))
        self.assertEqual(self.publications,[run1,run2])

    def test_second_episode_not_recovered_preserves_first_history(self):
        first,run1,after1,_ = self.episode(0)
        self.rearm(first)
        prior = lookup_receipt(self.a,self.w,first)
        second,run2,after2,_ = self.episode(1)
        signal = self.contexts[after2][1]['verified_signals'][-1]['signal']
        signal['enterprise']['measurement']['samples_ms'] = [100]*5
        signal['observation']['value'] = 100
        before = snapshot(self.a)
        with self.assertRaises(FenceRejected):
            self.rearm(second)
        self.assertEqual(snapshot(self.a),before)
        self.assertEqual(self.state(),((1,'COMMITTED'),'BUSY'))
        self.assertEqual(self.a.execute('SELECT run_id,receipt FROM collector_history').fetchall(),
                         [(run1,prior['receipt_sha256'])])
        calls = list(self.worker_calls)
        with self.assertRaises(RestoreBlocked):
            self.rearm(second)
        self.assertEqual(self.worker_calls,calls)
        self.assertEqual(self.publications,[run1,run2])


if __name__ == '__main__':
    unittest.main()
