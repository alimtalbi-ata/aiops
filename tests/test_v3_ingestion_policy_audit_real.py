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


if __name__ == '__main__':
    unittest.main()
