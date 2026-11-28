"""Real Verify algorithm and file-backed SQLite; trusted reader fixtures only."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import tempfile
import unittest

from authority_guard_operations_candidate import AdmissionIdentity, publish_once, lookup_receipt
from authority_restore_guard_candidate import provision_witness, snapshot, RestoreBlocked
from collector_admission_fence import initialize, provision, FenceRejected
from collector_receipt import digest
from continuous_collector import batch, SCOPE
from collector_rearm_verify import rearm_from_verified_measurement
from test_collector_transition import response_for, persisted_fixture

RUN = 'RUN-0000000000000001'
AFTER = 'RUN-0000000000000002'
SLOT = ('synthetic-demo', 'NODE-CI-ROOT', 'COLLECTOR-one')
TOKEN = 'a' * 64


class RearmVerifyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.a = sqlite3.connect(Path(tmp.name) / 'authority.db')
        self.w = sqlite3.connect(Path(tmp.name) / 'witness.db')
        self.addCleanup(self.a.close)
        self.addCleanup(self.w.close)
        initialize(self.a)
        provision(self.a, SLOT, TOKEN)
        provision_witness(self.a, self.w)
        now = datetime.now(timezone.utc)
        self.stamp = lambda age: (now - timedelta(seconds=age)).strftime('%Y-%m-%dT%H:%M:%SZ')
        rows = batch(*[{'at': self.stamp(age), 'median': value, 'samples': [value]*5}
                       for age, value in ((12, 10), (8, 100))])
        self.response = response_for(rows)
        self.identity = AdmissionIdentity(SLOT, TOKEN, 0, rows[0]['id'][:32],
                                          self.response['admission']['batch_sha256'])
        self.receipt_hash = digest(self.response)
        publish_once(self.a, self.w, self.identity, lambda *args: (RUN, self.receipt_hash))
        original = persisted_fixture(rows)
        refs = original[1]['evidence']
        incident = original[0]['run']['incident_id']
        self.action = {'receipt_id': 'ACT-'+'b'*32, 'classification': 'SYNTHETIC_LAB_ACTION_RECEIPT',
                       'status': 'SIMULATED', 'executed_on_host': False, 'production_authorized': False,
                       'operational_decision': 'DENY', 'completed_at': self.stamp(5),
                       'binding': {'run_id': RUN, 'workflow_id': RUN, 'incident_id': incident,
                                   'context_sha256': digest([incident, RUN, sorted(refs, key=lambda x:x['evidence_id'])]),
                                   'receipt_id': 'HITL-'+'c'*32, 'receipt_sha256': 'd'*64,
                                   'lab_action': {'action': 'RESET_LAB_HTTP_DELAY', 'resource': SLOT[1],
                                                  'target_id': 'e'*32}}}
        action_hash = digest(self.action)
        old = [deepcopy(row['signal']) for row in original[1]['verified_signals']]
        event = {'event_id': 'action', 'source': 'event:fixture', 'sha256': digest('action'),
                 'enterprise': dict(SCOPE, occurred_at=self.stamp(4),
                                    message='Temporal lab action receipt '+action_hash+'; original run '+RUN)}
        recovery = {'event_id': 'recovery', 'source': 'metric:fixture', 'sha256': digest('recovery'),
                    'enterprise': dict(SCOPE, occurred_at=self.stamp(1),
                        measurement={'classification':'MEASURED_SYNTHETIC_LAB',
                                     'method':'HTTP_MONOTONIC_MEDIAN_5','samples_ms':[10]*5}),
                    'observation': {'metric':'latency_ms','phase':'recovery','value':10}}
        after_rows = [{'evidence_id':'AFTER-'+str(i),'payload_hash':digest([AFTER,sig]),'signal':sig}
                      for i,sig in enumerate(old+[event,recovery])]
        after = ({'run': {'run_id': AFTER, 'incident_id':'INC-CI-INGEST-'+'f'*32,'mode':'DEMO'},
                  'production_authorized':False},
                 {'run_id':AFTER,'classification':'SYNTHETIC_LAB_CONTEXT','production_authorized':False,
                  'policy':'DENY','root':SLOT[1],'evidence':[
                      {k:row[k] for k in ('evidence_id','payload_hash')} for row in after_rows],
                  'verified_signals':after_rows})
        self.contexts = {RUN:original, AFTER:after}
        self.resolved = {'admission_response':self.response,'comparison_run_id':AFTER,
                         'action_receipt_id':self.action['receipt_id'],'action_receipt_sha256':action_hash}
        self.calls = 0

    def state(self):
        return (self.a.execute('SELECT generation,state FROM collector_fence').fetchone(),
                self.w.execute('SELECT state FROM guard').fetchone()[0])

    def resolve(self, binding):
        self.calls += 1
        self.assertEqual(self.state(), ((0,'COMMITTED'),'BUSY'))
        self.assertEqual(binding['receipt_sha256'], self.receipt_hash)
        return self.resolved

    def rearm(self):
        return rearm_from_verified_measurement(
            self.a,self.w,self.identity,resolve_recovery=self.resolve,
            read_context=lambda rid:deepcopy(self.contexts[rid]),
            read_action_receipt=lambda rid:deepcopy(self.action))

    def test_real_verify_rearms_and_archives(self):
        self.assertEqual(self.rearm()['generation'],1)
        self.assertEqual(self.state(),((1,'ARMED'),'READY'))
        history = lookup_receipt(self.a,self.w,self.identity)
        self.assertEqual(history['comparison_run_id'],AFTER)
        self.assertEqual(len(history['verify_sha256']),64)
        with self.assertRaises(FenceRejected):
            self.rearm()
        self.assertEqual(self.calls,1)

    def test_not_recovered_preserves_latch(self):
        signal=self.contexts[AFTER][1]['verified_signals'][-1]['signal']
        signal['enterprise']['measurement']['samples_ms']=[100]*5
        signal['observation']['value']=100
        before=snapshot(self.a)
        with self.assertRaises(FenceRejected):
            self.rearm()
        self.assertEqual(self.state(),((0,'COMMITTED'),'BUSY'))
        self.assertEqual(snapshot(self.a),before)

    def test_wrong_admission_digest_fails_closed(self):
        self.resolved['admission_response']=deepcopy(self.response)
        self.resolved['admission_response']['admission']['resource']='NODE-CI-OTHER'
        with self.assertRaises(FenceRejected):
            self.rearm()
        self.assertEqual(self.state(),((0,'COMMITTED'),'BUSY'))

    def test_action_receipt_digest_is_not_admission_digest(self):
        self.resolved['action_receipt_sha256']=self.receipt_hash
        with self.assertRaises(ValueError):
            self.rearm()
        self.assertEqual(self.state(),((0,'COMMITTED'),'BUSY'))

    def test_reader_scope_mismatch_fails_closed(self):
        self.contexts[AFTER][1]['verified_signals'][-1]['signal']['enterprise']['asset_id']='NODE-CI-OTHER'
        with self.assertRaises(ValueError):
            self.rearm()
        self.assertEqual(self.state(),((0,'COMMITTED'),'BUSY'))

    def test_matching_original_and_comparison_signal_tamper_fails_closed(self):
        # Both readers agree, and all reference hashes remain unchanged.
        # The admitted response is the independent original signal binding.
        for rid in (RUN, AFTER):
            signal = next(row['signal'] for row in self.contexts[rid][1]['verified_signals']
                          if row['signal']['source'].startswith('log:'))
            signal['enterprise']['message'] = 'altered persisted projection'
        before = snapshot(self.a)
        with self.assertRaises(FenceRejected):
            self.rearm()
        self.assertEqual(self.state(), ((0, 'COMMITTED'), 'BUSY'))
        self.assertEqual(snapshot(self.a), before)

    def test_unavailable_resolver_latches_without_retry(self):
        def fail(binding):
            raise OSError('fixture unavailable')
        with self.assertRaises(OSError):
            rearm_from_verified_measurement(self.a,self.w,self.identity,resolve_recovery=fail,
                read_context=lambda rid:None,read_action_receipt=lambda rid:None)
        self.assertEqual(self.state(),((0,'COMMITTED'),'BUSY'))
        with self.assertRaises(RestoreBlocked):
            self.rearm()
        self.assertEqual(self.calls,0)


if __name__ == '__main__':
    unittest.main()
