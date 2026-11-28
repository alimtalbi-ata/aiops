"""Bounded metric snapshots from synthetic ledger rows; no model invocation."""
import json,sqlite3,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from contextlib import closing
from enterprise_context import digest
from gamma_ai_telemetry import bounded_metrics

A,B,C=['RUN-'+x*16 for x in 'ABC']
class BoundedMetricsTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.clock=SimpleNamespace(path=Path(temp.name)/'ledger.sqlite3')
        with closing(sqlite3.connect(self.clock.path)) as db,db:
            db.execute('CREATE TABLE ai_invocation_reviews(review_id TEXT PRIMARY KEY,payload TEXT NOT NULL,payload_hash TEXT NOT NULL)')
    def insert(self,i,model='fixture',status='VALIDATED',tokens=15,ids=(A,B),empty=False):
        call={'role':'ANALYST','model':model,'prompt_version':'E23_V1','request_bytes':10,'request_count':1,'retry_count':0,'cost':None,'ttft_ms':None,'provider_identity_attested':False,'usage_source':'provider_reported' if tokens is not None else 'unavailable','prompt_tokens':tokens-5 if tokens is not None else None,'completion_tokens':5 if tokens is not None else None,'total_tokens':tokens,'latency_ms':10,'status':status}
        record={'classification':'SYNTHETIC_AI_INVOCATION_LEDGER_E23','review_id':f'AI-{i:032x}','recorded_at':'2026-01-01T00:00:00+00:00','run_ids':sorted(ids),'correlation_sha256':'a'*64,'context_sha256':'b'*64,'state':'UNKNOWN','invocations':[] if empty else [call],'production_authorized':False,'operational_decision':'DENY'}
        with closing(sqlite3.connect(self.clock.path)) as db,db:
            db.execute('INSERT INTO ai_invocation_reviews VALUES(?,?,?)',(record['review_id'],json.dumps(record),digest(record)))
    def test_bound_and_no_identifiers(self):
        for i in range(100):self.insert(i,model=f'model-{i}')
        result=bounded_metrics(self.clock,[A,B],['model-0','model-1','model-2','model-3'])
        self.assertEqual(len(result['groups']),5)
        self.assertEqual(sum(g['invocations'] for g in result['groups']),100)
        self.assertEqual(next(g for g in result['groups'] if g['profile']=='OTHER')['invocations'],96)
        for value in (A,B,'model-0','model-99','E23_V1','AI-'):
            self.assertNotIn(value,json.dumps(result))
    def test_statuses_and_partial_usage(self):
        self.insert(1,model='a');self.insert(2,model='b',status='REJECTED',tokens=None);self.insert(3,model='c',status='UNAVAILABLE_OR_INVALID',tokens=None)
        g=bounded_metrics(self.clock,[A,B])['groups'][0]
        self.assertEqual(g['status_counts'],{'VALIDATED':1,'REJECTED':1,'UNAVAILABLE_OR_INVALID':1})
        self.assertEqual((g['usage_reported_count'],g['usage_unavailable_count'],g['reported_partial_total_tokens'],g['total_tokens']),(1,2,15,None))
        self.assertNotIn('latency_p95_ms',g)
    def test_full_usage(self):
        self.insert(1,model='a');self.insert(2,model='b',tokens=20)
        self.assertEqual(bounded_metrics(self.clock,[A,B])['groups'][0]['total_tokens'],35)
    def test_no_usage(self):
        self.insert(1,tokens=None)
        g=bounded_metrics(self.clock,[A,B])['groups'][0]
        self.assertIsNone(g['reported_partial_total_tokens']);self.assertIsNone(g['total_tokens'])
    def test_zero_calls_not_attested(self):
        self.insert(1,empty=True)
        r=bounded_metrics(self.clock,[A,B]);self.assertEqual((r['state'],r['review_count'],r['invocation_count']),('AVAILABLE',1,0));self.assertFalse(r['model_execution_attested'])
    def test_scope_read_only(self):
        self.insert(1);self.insert(2,ids=(A,C));before=self.clock.path.read_bytes()
        self.assertEqual(bounded_metrics(self.clock,[A,B])['invocation_count'],1)
        self.assertEqual(bounded_metrics(self.clock,[A])['state'],'NO_RECEIPTS')
        self.assertEqual(before,self.clock.path.read_bytes())
    def test_invalid_profiles(self):
        for profiles in (['a']*2,['a','b','c','d','e'],['bad\nlabel'],[None],'a'):
            with self.subTest(profiles=profiles),self.assertRaises(ValueError):bounded_metrics(self.clock,[A,B],profiles)
    def test_corrupt_hash(self):
        self.insert(1)
        with closing(sqlite3.connect(self.clock.path)) as db,db:db.execute("UPDATE ai_invocation_reviews SET payload_hash='bad'")
        with self.assertRaisesRegex(ValueError,'corrupt ledger'):bounded_metrics(self.clock,[A,B])

if __name__=='__main__':unittest.main(verbosity=2)
