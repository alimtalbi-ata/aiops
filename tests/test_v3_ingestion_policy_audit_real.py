"""Real HTTP Core, Policy, Evidence and PostgreSQL; no SQL fixture writes."""
import hashlib
import json
import os
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import psycopg
import requests

CORE = 'http://127.0.0.1:1810'
EVIDENCE = 'http://127.0.0.1:1815'
TOKEN = os.environ['AIOPS_INTERNAL_TOKEN']


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


class IngestionPolicyAudit(unittest.TestCase):
    def post(self, url, body, token=TOKEN, expected=200):
        response = requests.post(url,json=body,headers={'Authorization':'Bearer '+token},
                                 timeout=10,allow_redirects=False)
        self.assertEqual(response.status_code,expected,response.text[:500])
        return response.json()

    def create_run(self):
        batch = digest(uuid.uuid4().hex)
        incident = self.post(CORE+'/api/incidents',{'external_id':'CI-INGEST-'+batch[:32],
            'title':'Synthetic gate integration','severity':'P3','synthetic':True,
            'source':'v3-synthetic-ingestion','payload':{'classification':'SYNTHETIC_INGESTION','batch_sha256':batch}})
        iid = incident['incident_id']
        rid = self.post(CORE+'/api/runs',{'mode':'DEMO','scenario_id':'CI-INGEST',
            'incident_id':iid,'idempotency_key':'ci-policy-audit-'+batch})['run_id']
        doc = {'run_id':rid,'incident_id':iid,'resource':'NODE-CI-ROOT',
               'signal':{'event_id':uuid.uuid4().hex,'source':'metric:fixture'}}
        ev = self.post(EVIDENCE+'/api/evidence',{'source':'v3-synthetic-ingestion',
            'claim':'synthetic CI signal','confidence':0.0,'provenance':{'synthetic':True,'run_id':rid},
            'payload':doc})
        self.assertEqual(ev['payload_hash'],digest(doc))
        return rid,iid,ev

    def snapshot(self,rid):
        with psycopg.connect(os.environ['DATABASE_URL']) as c:
            gates = c.execute("select gate_id,state,decision,evidence_ids from aiops.gates where run_id=%s order by gate_id",(rid,)).fetchall()
            audits = c.execute("select audit_id,request_id,payload from aiops.api_audit where path=%s order by audit_id",
                               ('/api/runs/'+rid+'/gates',)).fetchall()
        return gates,audits

    def test_real_policy_gate_and_audit_same_run_fail_closed(self):
        rid,iid,ev = self.create_run()
        _,_,foreign = self.create_run()
        route = CORE+'/api/runs/'+rid+'/gates'
        body = {'stage':'POLICY','evidence_ids':[ev['evidence_id']]}
        self.assertEqual(self.snapshot(rid),([],[]))
        self.post(route,body,token='invalid',expected=401)
        self.post(route,{**body,'decision':'ALLOW'},expected=422)
        self.post(route,{**body,'evidence_ids':[foreign['evidence_id']]},expected=422)
        self.post(route,{**body,'evidence_ids':[ev['evidence_id']]*2},expected=422)
        self.post(route,{**body,'evidence_ids':[ev['evidence_id'],foreign['evidence_id']]},expected=422)
        missing = 'EVD-'+uuid.uuid4().hex[:16].upper()
        self.post(route,{**body,'evidence_ids':[missing]},expected=422)
        self.assertEqual(self.snapshot(rid),([],[]))
        receipt = self.post(route,body)
        self.assertEqual(receipt['run_id'],rid)
        self.assertEqual(receipt['incident_id'],iid)
        self.assertEqual(receipt['policy_response']['decision'],'SIMULATE')
        self.assertIs(receipt['production_authorized'],False)
        self.assertIs(receipt['hitl_approval_verified'],False)
        self.assertEqual(receipt['evidence_sha256'],{ev['evidence_id']:ev['payload_hash']})
        saved = self.snapshot(rid)
        self.assertEqual(saved[0],[(receipt['gate_id'],'PASS','SIMULATE',[ev['evidence_id']])])
        record = {k:v for k,v in receipt.items() if k!='audit_id'}
        self.assertEqual(saved[1],[(receipt['audit_id'],receipt['gate_id'],record)])
        h = record.pop('record_sha256')
        self.assertEqual(h,digest(record))
        self.assertEqual(self.post(route,body),receipt)
        self.assertEqual(self.snapshot(rid),saved)
        extra_doc = {'run_id':rid,'incident_id':iid,'resource':'NODE-CI-ROOT',
                     'signal':{'event_id':uuid.uuid4().hex,'source':'log:fixture'}}
        extra = self.post(EVIDENCE+'/api/evidence',{'source':'v3-synthetic-ingestion',
            'claim':'additional synthetic CI signal','confidence':0.0,
            'provenance':{'synthetic':True,'run_id':rid},'payload':extra_doc})
        self.assertEqual(extra['payload_hash'],digest(extra_doc))
        self.post(route,{'stage':'POLICY','evidence_ids':[ev['evidence_id'],extra['evidence_id']]},expected=409)
        self.post(route,{'stage':'POLICY','evidence_ids':[extra['evidence_id']]},expected=409)
        self.assertEqual(self.snapshot(rid),saved)
        self.assertEqual(self.post(route,body),receipt)
        observed = requests.get(CORE+'/api/runs/'+rid+'/gates',timeout=5).json()['items']
        self.assertEqual([(x['stage'],x['state'],x['decision'],x['evidence_ids']) for x in observed],
                         [('POLICY','PASS','SIMULATE',[ev['evidence_id']])])


    def test_concurrent_policy_requests_commit_exactly_once(self):
        rid,iid,ev = self.create_run()
        route = CORE+'/api/runs/'+rid+'/gates'
        body = {'stage':'POLICY','evidence_ids':[ev['evidence_id']]}
        self.assertEqual(self.snapshot(rid),([],[]))
        start = Barrier(2,timeout=5)

        def submit():
            start.wait()
            response = requests.post(route,json=body,
                headers={'Authorization':'Bearer '+TOKEN},timeout=15,allow_redirects=False)
            return response.status_code,response.json()

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(submit)
            second = executor.submit(submit)
            responses = [first.result(timeout=20),second.result(timeout=20)]
        self.assertEqual(sorted(status for status,_ in responses),[200,200],responses)
        self.assertEqual(responses[0][1],responses[1][1])
        receipt = next(payload for status,payload in responses if status==200)
        self.assertEqual(receipt['run_id'],rid)
        self.assertEqual(receipt['incident_id'],iid)
        self.assertEqual(receipt['evidence_sha256'],{ev['evidence_id']:ev['payload_hash']})
        self.assertEqual(receipt['policy_response']['decision'],'SIMULATE')
        self.assertIs(receipt['production_authorized'],False)
        self.assertIs(receipt['hitl_approval_verified'],False)
        record = {k:v for k,v in receipt.items() if k!='audit_id'}
        saved = self.snapshot(rid)
        self.assertEqual(saved, ([(receipt['gate_id'],'PASS','SIMULATE',[ev['evidence_id']])],
                                [(receipt['audit_id'],receipt['gate_id'],record)]))
        fingerprint = record.pop('record_sha256')
        self.assertEqual(fingerprint,digest(record))
        self.assertEqual(self.post(route,body),receipt)
        self.assertEqual(self.snapshot(rid),saved)


    def test_measured_observation_real_http_and_replay(self):
        rid,iid,ev = self.create_run()
        node = 'NODE-CI-ENT-OBS-'+uuid.uuid4().hex.upper()
        # Only topology is a CI fixture. Observations must originate from real API calls.
        with psycopg.connect(os.environ['DATABASE_URL']) as c:
            c.execute("insert into aiops.twin_nodes(node_id,type,name) values(%s,'asset','CI measurement asset')",(node,))
        def measurement(value):
            doc = {'run_id':rid,'incident_id':iid,'resource':node,'signal':{
                'event_id':uuid.uuid4().hex,'source':'metric:fixture',
                'observation':{'metric':'latency_ms','phase':'incident','value':value},
                'enterprise':{'asset_id':node,'occurred_at':'2026-11-28T17:00:00Z',
                              'measurement':{'classification':'MEASURED_SYNTHETIC_LAB',
                                  'method':'HTTP_MONOTONIC_MEDIAN_5','samples_ms':[119,120,121,122,123]}}}}
            result = self.post(EVIDENCE+'/api/evidence',{'source':'v3-synthetic-ingestion',
                'claim':'CI measured latency','confidence':0.0,
                'provenance':{'synthetic':True,'run_id':rid},'payload':doc})
            self.assertEqual(result['payload_hash'],digest(doc))
            return result
        def observations():
            with psycopg.connect(os.environ['DATABASE_URL']) as c:
                return c.execute("select observation_id,node_id,metric,value,unit,observed_at,known_at,status,evidence_id,payload from aiops.observations where payload->>'run_id'=%s order by observation_id",(rid,)).fetchall()
        route=CORE+'/api/runs/'+rid+'/gates'
        invalid=measurement(122)
        self.post(route,{'stage':'POLICY','evidence_ids':[invalid['evidence_id']]},expected=422)
        self.assertEqual(observations(),[])
        self.assertEqual(self.snapshot(rid),([],[]))
        measured=measurement(121)
        body={'stage':'POLICY','evidence_ids':[measured['evidence_id']]}
        receipt=self.post(route,body)
        self.assertEqual(receipt['policy_response']['decision'],'SIMULATE')
        saved=observations()
        self.assertEqual(len(saved),1)
        oid,asset,metric,value,unit,occurred,known,status,eid,payload=saved[0]
        self.assertEqual((asset,metric,value,unit,status,eid),(node,'latency_ms',121,'ms','UNKNOWN',measured['evidence_id']))
        self.assertEqual(occurred.timestamp(),__import__('datetime').datetime.fromisoformat('2026-11-28T17:00:00+00:00').timestamp())
        self.assertEqual(payload['run_id'],rid)
        self.assertEqual(payload['incident_id'],iid)
        self.assertEqual(payload['evidence_sha256'],measured['payload_hash'])
        self.assertIs(payload['production_authorized'],False)
        gates_and_audits=self.snapshot(rid)
        self.assertEqual(self.post(route,body),receipt)
        self.assertEqual(observations(),saved)
        self.assertEqual(self.snapshot(rid),gates_and_audits)
        self.post(route,{'stage':'POLICY','evidence_ids':[ev['evidence_id']]},expected=409)
        self.assertEqual(observations(),saved)
        self.assertEqual(self.snapshot(rid),gates_and_audits)


    def test_measured_impact_http_topology_and_atomic_replay(self):
        rid,iid,_ = self.create_run()
        suffix=uuid.uuid4().hex.upper()
        asset='NODE-CI-ENT-ASSET-'+suffix
        app='NODE-CI-ENT-APP-'+suffix
        # Topology only; all observations, assessments and Policy rows come from APIs.
        with psycopg.connect(os.environ['DATABASE_URL']) as c:
            c.execute("insert into aiops.twin_nodes(node_id,type,name) values(%s,'asset','CI asset'),(%s,'application','CI application')",(asset,app))
        def signal(phase,value,second):
            doc={'run_id':rid,'incident_id':iid,'resource':asset,'signal':{
                'event_id':uuid.uuid4().hex,'source':'metric:fixture',
                'observation':{'metric':'latency_ms','phase':phase,'value':value},
                'enterprise':{'asset_id':asset,'application_id':app,'occurred_at':f'2026-11-28T17:00:0{second}Z',
                              'measurement':{'classification':'MEASURED_SYNTHETIC_LAB','method':'HTTP_MONOTONIC_MEDIAN_5','samples_ms':[value]*5}}}}
            result=self.post(EVIDENCE+'/api/evidence',{'source':'v3-synthetic-ingestion','claim':'CI latency pair',
                'confidence':0.0,'provenance':{'synthetic':True,'run_id':rid},'payload':doc})
            self.assertEqual(result['payload_hash'],digest(doc))
            return result
        def state():
            with psycopg.connect(os.environ['DATABASE_URL']) as c:
                obs=c.execute("select to_jsonb(o) from aiops.observations o where payload->>'run_id'=%s order by observation_id",(rid,)).fetchall()
                impacts=c.execute("select assessment_id,incident_id,service_id,impact_state,score,rationale,evidence_ids,created_at from aiops.impact_assessments where run_id=%s order by assessment_id",(rid,)).fetchall()
            return obs,impacts,self.snapshot(rid)
        b,i=signal('baseline',10,1),signal('incident',120,2)
        refs={x['evidence_id']:x['payload_hash'] for x in (b,i)}
        body={'stage':'POLICY','evidence_ids':sorted(refs)}
        route=CORE+'/api/runs/'+rid+'/gates'
        # Missing dependency: both observations already attempted in the transaction
        # must roll back together with the assessment and gate/audit.
        self.post(route,body,expected=409)
        self.assertEqual(state(),([],[],([],[])))
        with psycopg.connect(os.environ['DATABASE_URL']) as c:
            c.execute("insert into aiops.twin_edges(edge_id,source_id,target_id,relation_type,confidence) values(%s,%s,%s,'depends_on',1)",('EDGE-CI-'+suffix,app,asset))
        receipt=self.post(route,body)
        self.assertEqual(receipt['policy_response']['decision'],'SIMULATE')
        saved=state()
        self.assertEqual(len(saved[0]),2)
        self.assertEqual(len(saved[1]),1)
        aid,incident,service,impact,score,rationale,eids,_=saved[1][0]
        self.assertEqual((incident,service,impact,score,eids),(iid,app,'UNKNOWN',0,sorted(refs)))
        reason=json.loads(rationale)
        self.assertEqual(reason['evidence_sha256'],refs)
        self.assertEqual(reason['score_semantics'],'NOT_EVALUATED')
        self.assertTrue(reason['latency_regression_observed'])
        self.assertFalse(reason['causality_established'])
        self.assertFalse(reason['production_authorized'])
        self.assertEqual(self.post(route,{'stage':'POLICY','evidence_ids':list(reversed(sorted(refs)))}),receipt)
        self.assertEqual(state(),saved)
        self.post(route,{'stage':'POLICY','evidence_ids':[b['evidence_id']]},expected=409)
        self.assertEqual(state(),saved)

        # Explicit upgrade scenario on this disposable CI run only. The original
        # Evidence, gate and Policy audit remain intact; derived rows alone are removed.
        import sys
        from pathlib import Path
        from unittest.mock import patch
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
        from shared.v3_legacy_measurement_migration import inspect_run,repair_run
        from core.main import _record_ingestion_policy_gate
        def inventory():
            with psycopg.connect(os.environ['DATABASE_URL']) as c:
                c.execute("set transaction isolation level repeatable read read only")
                return inspect_run(c,rid)
        def migration_audit():
            with psycopg.connect(os.environ['DATABASE_URL']) as c:
                return c.execute("select audit_id,payload from aiops.api_audit where path=%s",
                                 ('/internal/migrations/v3-measurement/'+rid,)).fetchall()
        def evidence_snapshot():
            with psycopg.connect(os.environ['DATABASE_URL']) as c:
                return c.execute("select to_jsonb(e) from aiops.evidence e where provenance->>'run_id'=%s order by evidence_id",(rid,)).fetchall()
        original_evidence=evidence_snapshot()
        self.assertEqual(inventory()['result'],'NO_REPAIR_NEEDED')
        self.assertEqual(migration_audit(),[])
        with psycopg.connect(os.environ['DATABASE_URL']) as c:
            c.execute("delete from aiops.impact_assessments where run_id=%s",(rid,))
            c.execute("delete from aiops.observations where payload->>'run_id'=%s and payload->>'classification'='V3_MEASURED_LAB_OBSERVATION'",(rid,))
        missing=state()
        self.assertEqual(missing,([],[],saved[2]))
        plan=inventory()
        self.assertEqual((plan['missing_observations'],plan['missing_impacts']),(2,1))
        self.assertEqual(plan['result'],'REVIEW_REQUIRED')
        self.assertEqual(state(),missing)
        self.post(route,body,expected=409)
        # A stale review cannot mutate data. A forced failure after inserting
        # projections must roll back to the savepoint even if caught by caller.
        with patch('core.main.requests.post',side_effect=AssertionError('unexpected Policy invocation')):
            with psycopg.connect(os.environ['DATABASE_URL']) as c:
                c.execute("set transaction isolation level serializable")
                with self.assertRaisesRegex(ValueError,'stale'):
                    repair_run(c,rid,'0'*64)
            with psycopg.connect(os.environ['DATABASE_URL']) as c:
                c.execute("set transaction isolation level serializable")
                with patch('shared.v3_legacy_measurement_migration.verify_impacts',side_effect=ValueError('forced rollback')):
                    with self.assertRaisesRegex(ValueError,'forced rollback'):
                        repair_run(c,rid,plan['plan_sha256'])
            self.assertEqual(state(),missing)
            self.assertEqual(migration_audit(),[])
            with psycopg.connect(os.environ['DATABASE_URL']) as c:
                c.execute("set transaction isolation level serializable")
                result=repair_run(c,rid,plan['plan_sha256'])
                self.assertFalse(result['committed'])
                self.assertEqual((result['observations_inserted'],result['impacts_inserted']),(2,1))
        repaired=state()
        self.assertEqual(repaired[2],saved[2])
        self.assertEqual(evidence_snapshot(),original_evidence)
        self.assertEqual(len(repaired[0]),2)
        self.assertEqual(len(repaired[1]),1)
        def logical_observations(rows):
            return [{k:v for k,v in row[0].items() if k!='known_at'} for row in rows]
        self.assertEqual(logical_observations(repaired[0]),logical_observations(saved[0]))
        self.assertEqual(repaired[1][0][:-1],saved[1][0][:-1])
        self.assertEqual(inventory()['result'],'NO_REPAIR_NEEDED')
        audit=migration_audit()
        self.assertEqual(len(audit),1)
        self.assertEqual(audit[0][0],result['audit_id'])
        record=dict(audit[0][1])
        sha=record.pop('record_sha256')
        self.assertEqual(digest(record),sha)
        self.assertEqual(record['reviewed_plan_sha256'],plan['plan_sha256'])
        self.assertEqual(record['verified_gate_sha256'],receipt['record_sha256'])
        self.assertEqual(record['verified_after_plan_sha256'],inventory()['plan_sha256'])
        self.assertEqual(self.post(route,body),receipt)
        self.assertEqual(state(),repaired)
        with psycopg.connect(os.environ['DATABASE_URL']) as c:
            c.execute("set transaction isolation level serializable")
            with self.assertRaisesRegex(ValueError,'stale'):
                repair_run(c,rid,plan['plan_sha256'])
        self.assertEqual(migration_audit(),audit)
        self.assertEqual(state(),repaired)


if __name__ == '__main__':
    unittest.main()
