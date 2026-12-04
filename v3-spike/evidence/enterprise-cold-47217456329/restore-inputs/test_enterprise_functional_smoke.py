import copy
import json
import tempfile
import unittest
from pathlib import Path
from enterprise_functional_smoke import qualify_functional, counts, boundary_ok, gamma_ok, BUSINESS, TWIN, SEEDS

BOUNDARY={'classification':'V3_TEMPORAL_BOUNDARY_RUNTIME','result':'PASS','production_authorized':False,'run_id':'RUN-'+'A'*16,'workflow_id':'RUN-'+'A'*16,'activities_completed':2,'core_status':'BLOCKED','business_stages_passed':0}
GAMMA={'classification':'V3_PINNED_GAMMA_HITL_RUNTIME','result':'PASS','production_authorized':False,'run_id':'RUN-'+'B'*16,'evidence':[{'evidence_id':'e1'},{'evidence_id':'e2'}],'decisions':[{'decision':'SIMULATE_ONLY','receipt_id':'h1'},{'decision':'DENY','receipt_id':'h2'}]}
class SmokeTests(unittest.TestCase):
    def run_case(self, bad=None):
        with tempfile.TemporaryDirectory() as tmp:
            bundle=Path(tmp);(bundle/'sql').mkdir()
            for name in SEEDS: (bundle/'sql'/name).write_text(name)
            (bundle/'poc-temporal-boundary-smoke.py').write_text('boundary')
            business=['0|0|0|0','1|1|0|0','1|1|0|0','2|3|2|1','2|3|2|1']; twin=['0|0','52|90','52|90','52|90']
            if bad=='seed': twin[1]='51|90'
            if bad=='delta': business[3]='2|3|3|1'
            if bad=='readback': business[-1]='2|3|2|2'
            calls=[]; restarted=False
            def compose(*args,input_text=None):
                nonlocal restarted
                calls.append((args,input_text))
                if args[0]=='restart': restarted=True; return ''
                if args[0]=='up': return ''
                if args[-1]==BUSINESS: return business.pop(0)
                if args[-1]==TWIN: return twin.pop(0)
                if input_text=='boundary':
                    row=copy.deepcopy(BOUNDARY)
                    if bad=='live': row['core_status']='SUCCEEDED'
                    return json.dumps(row)
                self.assertIn(input_text,SEEDS);return ''
            def gamma(mode,previous):
                row=copy.deepcopy(GAMMA)
                if bad=='replay' and mode=='replay': row['evidence'][0]['evidence_id']='changed'
                return row
            def healthy(): return {'core':'changed' if restarted and bad=='identity' else 'id'}
            r=qualify_functional(bundle,compose,lambda:None,healthy,{'core':'id'},gamma)
            self.assertEqual(len([c for c in calls if c[1] in SEEDS]),6)
            self.assertTrue(any(c[0][0]=='restart' for c in calls))
            return r
    def test_exact_flow(self):
        r=self.run_case();self.assertEqual(r['business_delta'],[1,2,2,1]);self.assertEqual((r['twin_nodes'],r['twin_edges']),(52,90));self.assertTrue(r['same_receipts_after_restart']);self.assertFalse(r['real_model_inference_qualified'])
    def test_seed_mismatch(self):
        with self.assertRaisesRegex(ValueError,'seed inventory mismatch'): self.run_case('seed')
    def test_delta_mismatch(self):
        with self.assertRaisesRegex(ValueError,'business delta mismatch'): self.run_case('delta')
    def test_live_boundary_mismatch(self):
        with self.assertRaisesRegex(ValueError,'boundary receipt mismatch'): self.run_case('live')
    def test_historical_evidence_changed(self):
        with self.assertRaisesRegex(ValueError,'historical receipts changed'): self.run_case('replay')
    def test_replay_db_change(self):
        with self.assertRaisesRegex(ValueError,'replay changed database rows'): self.run_case('readback')
    def test_container_identity_changed(self):
        with self.assertRaisesRegex(ValueError,'service identity changed after restart'): self.run_case('identity')
    def test_counts_format(self):
        with self.assertRaisesRegex(ValueError,'invalid count receipt'): counts('1|garbage',2)
    def test_historical_approval_not_operational(self):
        row=copy.deepcopy(GAMMA);row['decisions'][0]['decision']='EXECUTE'
        with self.assertRaisesRegex(ValueError,'HITL coverage mismatch'): gamma_ok(row)
if __name__=='__main__': unittest.main(verbosity=2)
