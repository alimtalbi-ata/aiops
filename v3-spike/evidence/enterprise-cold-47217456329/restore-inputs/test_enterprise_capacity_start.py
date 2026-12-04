import copy,json,runpy,tempfile,unittest,zipfile
from pathlib import Path
from enterprise_capacity_start import verify_graph,verify_roles,verify_campaign,PROJECT,ROLE_NAMES
from enterprise_restore_inputs import SOURCE,pref
from test_enterprise_base_start import fixture_config,BASE,BUNDLE,SUP

ROLES={'V3_CAPACITY_'+r+'_TOKEN':str(i+1)*64 for i,r in enumerate(ROLE_NAMES)}

def graph(state):
    cfg=fixture_config();cfg['name']=PROJECT
    for kind in ('networks','volumes'):
        for name,row in cfg[kind].items():row['name']=PROJECT+'_'+name
    for name in ('policy','worker'):
        env=cfg['services'][name]['environment'];env.update(AIOPS_LAB_AUTONOMY_PROFILE='CAPACITY_DISPOSABLE_LAB_V1',AIOPS_INTERNAL_TOKEN='a'*64)
        env.update({k:v for k,v in ROLES.items() if (name=='policy' and not k.endswith('_ACTIVITY_TOKEN')) or (name=='worker' and (k.endswith('_ACTIVITY_TOKEN') or k.endswith('_READBACK_TOKEN')))})
    cfg['services']['worker']['environment']['AIOPS_V3_CAPACITY_TARGET']='http://capacity-target:817'
    cfg['services']['policy']['volumes']=[{'type':'bind','source':str(state/'policy-capacity'),'target':'/var/lib/aiops-lab-policy','read_only':False}]
    return cfg

def receipt():
    return {'classification':'V3_OCI_CAPACITY_BOUNDED_CAMPAIGN','result':'PASS','source_sha':SOURCE,'bom_sha256':pref('bom'),'production_authorized':False,'l4_ready':False,'services_preserved':9,'recovered':3,'learned':3,'negative_escalated':3,'recurrences':3,'worker_history':{'strict_pass':True,'worker_history_bound':3},'readback_inference_performed':False,'readback_workflow_submissions':0,'product_build':False,'runner_ci_flags_used':False,'gamma_desktop_viewports':[{'viewport':{'width':w,'height':h},'screenshots':27,'same_semantic_projection':True} for w,h in [(1600,1000),(1366,768),(1920,1080)]]}

class CapacityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.state=Path(tmp.name).resolve()
        with zipfile.ZipFile(SUP) as z: raw=z.read('v3-spike/kit/capacity_profile_contract.py')
        p=self.state/'capacity_profile_contract.py';p.write_bytes(raw);self.validate=runpy.run_path(str(p))['validate']
    def check(self,cfg):verify_graph(cfg,BASE,BUNDLE,self.state,self.validate)
    def test_signed_contract_and_base(self):self.check(graph(self.state))
    def test_policy_mount_foreign(self):
        cfg=graph(self.state);cfg['services']['policy']['volumes'][0]['source']='/tmp/foreign'
        with self.assertRaisesRegex(ValueError,'policy storage mismatch'):self.check(cfg)
    def test_public_gamma_refused(self):
        cfg=graph(self.state);cfg['services']['gamma']['ports'][0]['host_ip']='0.0.0.0'
        with self.assertRaisesRegex(ValueError,'gamma exposure'):self.check(cfg)
    def test_role_leak(self):
        cfg=graph(self.state);cfg['services']['gamma']['environment']['V3_CAPACITY_ISSUER_TOKEN']=ROLES['V3_CAPACITY_ISSUER_TOKEN']
        with self.assertRaisesRegex(ValueError,'foreign role credentials'):self.check(cfg)
    def test_runtime_role_leak(self):
        with self.assertRaisesRegex(ValueError,'role leakage'):verify_roles('gamma',{'Config':{'Env':['V3_CAPACITY_ISSUER_TOKEN=foreign']}},ROLES)
    def test_runtime_role_exact(self):
        cfg=graph(self.state)
        for name in ('worker','policy'):
            verify_roles(name,{'Config':{'Env':[k+'='+str(v) for k,v in cfg['services'][name]['environment'].items()]}},ROLES)
    def test_exact_receipt(self):self.assertEqual(verify_campaign(receipt())['recovered'],3)
    def test_wrong_bom(self):
        r=receipt();r['bom_sha256']='sha256:'+'0'*64
        with self.assertRaisesRegex(ValueError,'campaign scope'):verify_campaign(r)
    def test_wrong_history(self):
        r=receipt();r['worker_history']['strict_pass']=False
        with self.assertRaisesRegex(ValueError,'worker histories'):verify_campaign(r)
    def test_new_replay_inference(self):
        r=receipt();r['readback_inference_performed']=True
        with self.assertRaisesRegex(ValueError,'unsafe replay'):verify_campaign(r)
    def test_missing_viewport(self):
        r=receipt();r['gamma_desktop_viewports'].pop()
        with self.assertRaisesRegex(ValueError,'desktop coverage'):verify_campaign(r)
if __name__=='__main__':unittest.main(verbosity=2)
