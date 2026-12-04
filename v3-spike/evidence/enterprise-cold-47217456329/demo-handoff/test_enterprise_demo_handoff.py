import copy,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from enterprise_demo_handoff import *

class HandoffTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.state=Path(temp.name).resolve();self.uid=os.getuid()
        (self.state/'bundle/sql').mkdir(parents=True);files={}
        base={'source_sha':SOURCE,'classification':'DISPOSABLE_POC_IMAGE_BOM','production_authorized':False,'images':{k:{} for k in SERVICES}}
        for name in BUNDLE_FILES:
            p=self.state/'bundle'/name;p.write_text(json.dumps(base) if name=='image-bom.json' else name);files[name]=sha(p)
        for name in FILES-{'bundle/manifest.json'}:
            p=self.state/name
            if name=='base-bom.json':p.write_text(json.dumps(base))
            elif not p.exists():p.write_text(name)
            p.chmod(0o600)
        p=self.state/'bundle/manifest.json';p.write_text(json.dumps({'source_sha':SOURCE,'production_authorized':False,'files':files}));p.chmod(0o600)
        self.containers={s:{'id':format(i+1,'064x'),'healthy':True,'running':True} for i,s in enumerate(sorted(SERVICES))}
        self.volumes={s:'volume-'+s for s in VOLUMES};self.networks={s:format(i+21,'064x') for i,s in enumerate(sorted(NETWORKS))}
        self.daemon='12345678-1234-1234-1234-123456789abc'
        self.campaign={'classification':'V3_OCI_CAPACITY_BOUNDED_CAMPAIGN','result':'PASS','source_sha':SOURCE,'bom_sha256':BOM,'production_authorized':False,'l4_ready':False,'services_preserved':9,'recovered':3,'learned':3,'negative_escalated':3,'recurrences':3,'gamma_browser_readback':'PASS','readback_inference_performed':False,'readback_workflow_submissions':0}
    def build(self):return build_handoff(self.state,self.uid,self.daemon,self.containers,self.volumes,self.networks,self.campaign)
    def verify(self,h):verify_handoff(h,self.state,self.uid,self.daemon,self.containers,self.volumes,self.networks)
    def test_exact(self):self.verify(self.build())
    def test_wrong_campaign(self):
        self.campaign['recovered']=2
        with self.assertRaisesRegex(ValueError,'campaign evidence'):self.build()
    def test_bad_daemon(self):
        h=self.build();self.daemon='different'
        with self.assertRaisesRegex(ValueError,'daemon identity'):self.verify(h)
    def test_foreign_container(self):
        h=self.build();self.containers['core']['id']='f'*64
        with self.assertRaisesRegex(ValueError,'resource identity'):self.verify(h)
    def test_foreign_volume(self):
        h=self.build();self.volumes['gamma-audit']='replacement'
        with self.assertRaisesRegex(ValueError,'resource identity'):self.verify(h)
    def test_changed_network(self):
        h=self.build();self.networks['edge']='f'*64
        with self.assertRaisesRegex(ValueError,'resource identity'):self.verify(h)
    def test_changed_secret(self):
        h=self.build();(self.state/'poc.env').write_text('changed')
        with self.assertRaisesRegex(ValueError,'deployment file'):self.verify(h)
    def test_public_secret(self):
        (self.state/'poc.env').chmod(0o644)
        with self.assertRaisesRegex(ValueError,'unsafe private file'):self.build()
    def test_symlink(self):
        p=self.state/'poc.env';p.unlink();p.symlink_to(self.state/'base-bom.json')
        with self.assertRaisesRegex(ValueError,'unsafe private file'):self.build()
    def test_changed_bundle(self):
        h=self.build();(self.state/'bundle/README.md').write_text('tampered')
        with self.assertRaisesRegex(ValueError,'bundle file mismatch'):self.verify(h)
    def test_stop(self):
        stopped={k:{**v,'running':False,'healthy':False} for k,v in self.containers.items()};compose=Mock()
        r=lifecycle('stop',Mock(side_effect=[self.containers,stopped]),compose,Mock(),Mock());compose.assert_called_once_with('stop','--timeout','20');self.assertEqual(r['running'],0)
    def test_start(self):
        stopped={k:{**v,'running':False,'healthy':False} for k,v in self.containers.items()};compose=Mock();gamma=Mock()
        r=lifecycle('start',Mock(side_effect=[stopped,self.containers]),compose,Mock(),gamma);compose.assert_called_once_with('start','--wait','--wait-timeout','300');gamma.assert_called_once();self.assertEqual(r['running'],9)
    def test_refuse_down(self):
        compose=Mock()
        with self.assertRaisesRegex(ValueError,'unsupported'):lifecycle('down',Mock(),compose,Mock(),Mock())
        compose.assert_not_called()
    def test_guard_failure(self):
        compose=Mock()
        with self.assertRaises(ValueError):lifecycle('stop',Mock(),compose,Mock(side_effect=ValueError('foreign')),Mock())
        compose.assert_not_called()
    def test_recreated_container(self):
        changed=copy.deepcopy(self.containers);changed['gamma']['id']='f'*64
        with self.assertRaisesRegex(ValueError,'service identities changed'):lifecycle('status',Mock(side_effect=[self.containers,changed]),Mock(),Mock(),Mock())

if __name__=='__main__':unittest.main(verbosity=2)
