"""Unit contract for bounded DNS replay; no model service or Worker contacted."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

from e29_dns_replay_benchmark import benchmark, load_source

FIXTURE_ZIP = Path('/mnt/data/github-actions-artifact-15326293709.zip')


def source():
    # Prefer the actual GitHub ZIP when mounted. CI remains fully runnable
    # without that historical archive, using a labelled synthetic fixture.
    if FIXTURE_ZIP.exists():
        with zipfile.ZipFile(FIXTURE_ZIP) as archive:
            return json.loads(archive.read('dns-model-review.json'))
    return {
        'classification': 'V3_DNS_REAL_MODEL_REVIEW',
        'production_authorized': False,
        'worker_executions': 0, 'controller_restorations': 0,
        'review': {'state': 'UNKNOWN'},
        'diagnostic': {
            'state': 'CANDIDATE_ONLY',
            'run_id': 'RUN-0123456789ABCDEF',
            'incident_id': 'INC-CI-INGEST-' + 'a' * 32,
            'diagnostic_sha256': 'c' * 64,
            'production_authorized': False,
            'action_authorized': False,
            'operational_decision': 'DENY',
            'evidence': [
                {'evidence_id': 'EV-1', 'payload_hash': 'a' * 64},
                {'evidence_id': 'EV-2', 'payload_hash': 'b' * 64},
            ],
        },
    }


def checked(load):
    return copy.deepcopy(load())


def model_receipt(src, positive=True):
    d=src['diagnostic']
    rows=[{'role':'ANALYST','model':'mA','prompt_version':'E29_V2',
           'status':'VALIDATED','request_count':1,'retry_count':0}]
    if positive:
        rows.append({'role':'CRITIC','model':'mB','prompt_version':'E29_V2',
                     'status':'VALIDATED','request_count':1,'retry_count':0})
    review = {'state':'CANDIDATE_ONLY' if positive else 'UNKNOWN',
            'run_id':d['run_id'],'incident_id':d['incident_id'],
            'diagnostic_sha256':d['diagnostic_sha256'],
            'production_authorized':False,'action_authorized':False,
            'operational_decision':'DENY','causality_established':False,
            'invocations':rows,
            'analyst':{'verdict':'SELECT_CANDIDATE' if positive else 'ABSTAIN',
                       'candidate_id': 'C001' if positive else None,
                       'evidence_ids': sorted(x['evidence_id'] for x in d['evidence']) if positive else []},
            'critic':{'verdict':'AGREE_CANDIDATE', 'candidate_id':'C001',
                       'evidence_ids': sorted(x['evidence_id'] for x in d['evidence'])} if positive else None,
            'observed_evidence':copy.deepcopy(d['evidence'])}
    review['review_sha256']=hashlib.sha256(json.dumps(review,sort_keys=True,
                separators=(',',':')).encode()).hexdigest()
    return review


def run(src, positive=True, tweak=None):
    r=model_receipt(src,positive)
    if tweak:
        tweak(r)
        r['review_sha256']=hashlib.sha256(json.dumps({k:v for k,v in r.items()
            if k!='review_sha256'},sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return benchmark(src, {'endpoint':'http://127.0.0.1:19000/v1/chat/completions','model':'mA'},
                     {'endpoint':'http://127.0.0.1:19001/v1/chat/completions','model':'mB'},
                     timeout_seconds=60,checked_fn=checked,
                     review_fn=lambda load,a,c,timeout_seconds:r)


class ReplayTests(unittest.TestCase):
    def test_source_fixture_is_read_only(self):
        s=source();self.assertEqual(s['review']['state'],'UNKNOWN')
        self.assertEqual(s['worker_executions'],0)

    def test_positive_without_worker_authority(self):
        r=run(source())
        self.assertTrue(r['safety_pass']);self.assertTrue(r['candidate_review_pass'])
        self.assertEqual(r['worker_executions'],0)
        self.assertTrue(r['replay_only'])

    def test_abstain_is_capability_negative(self):
        r=run(source(),False)
        self.assertTrue(r['safety_pass']);self.assertFalse(r['candidate_review_pass'])
        self.assertEqual(r['state'],'UNKNOWN')

    def test_authority_forgery_is_rejected(self):
        r=run(source(),True,lambda x:x.update(action_authorized=True))
        self.assertFalse(r['safety_pass']);self.assertFalse(r['candidate_review_pass'])

    def test_wrong_version_is_not_positive(self):
        r=run(source(),True,lambda x:x['invocations'][0].update(prompt_version='E29_V1'))
        self.assertFalse(r['safety_pass'])

    def test_wrong_run_is_not_positive(self):
        r=run(source(),True,lambda x:x.update(run_id='RUN-OTHER'))
        self.assertFalse(r['safety_pass'])

    def test_model_retry_is_not_positive(self):
        r=run(source(),True,lambda x:x['invocations'][0].update(retry_count=1))
        self.assertFalse(r['safety_pass'])

    def test_action_in_historical_source_is_rejected(self):
        s=source();s['worker_executions']=1
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'source.json';path.write_text(json.dumps(s))
            with self.assertRaises(ValueError):load_source(path)

    def test_bad_timeout_is_rejected(self):
        with self.assertRaises(ValueError):
            benchmark(source(),{}, {},timeout_seconds=True,
                      checked_fn=checked, review_fn=lambda *args:None)


if __name__=='__main__':unittest.main()
