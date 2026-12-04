import copy
import json
from pathlib import Path
import unittest
import zipfile
import yaml
from enterprise_base_start import assemble, project_bom, verify_config, project_inventory, SERVICES, VOLUMES, NETWORKS
from enterprise_restore_inputs import verified_inputs

HERE=Path(__file__).parent
SUP=HERE/'github-actions-artifact-15780556061.zip'
PROOF=HERE/'github-actions-artifact-15781106658.zip'
with zipfile.ZipFile(PROOF) as z: BOM=json.loads(z.read('image-bom.json'))
IMAGES={k:{**v,'cold_engine_image_id':v['engine_image_id']} for k,v in BOM['images'].items()}
PROJECT='v3-autonomous-test'
BUNDLE=Path('/tmp/base-install')
BASE=project_bom(BOM,IMAGES)

def fixture_config():
    with zipfile.ZipFile(SUP) as z: text=z.read('v3-spike/kit/release-lab/compose.template.yml').decode()
    for name in SERVICES: text=text.replace('@IMAGE_'+name+'@',BASE['images'][name]['reference'])
    cfg=yaml.safe_load(text);cfg['name']=PROJECT
    for kind in ('networks','volumes'):
        for name,row in cfg[kind].items(): row['name']=PROJECT+'_'+name
    for row in cfg['services'].values():
        mounts=[]
        for v in row.get('volumes',[]):
            parts=v.split(':'); source,target=parts[:2]; bind=source.startswith('./')
            mounts.append({'type':'bind' if bind else 'volume','source':str(BUNDLE/source[2:]) if bind else source,'target':target,'read_only':len(parts)==3 and parts[2]=='ro'})
        row['volumes']=mounts
        if row.get('ports'): row['ports']=[{'host_ip':'127.0.0.1','published':'18080','target':18080,'protocol':'tcp'}]
    return cfg

class BaseTests(unittest.TestCase):
    def test_exact_assembly(self):
        with verified_inputs(SUP,PROOF) as (inputs,_):
            bundle,base=assemble(inputs,BOM,IMAGES)
            self.assertEqual(set(base['images']),SERVICES)
            self.assertEqual(len(json.loads((bundle/'manifest.json').read_text())['files']),14)
            self.assertNotIn('@IMAGE_', (bundle/'compose.yml').read_text())
    def test_local_projection(self):
        images=copy.deepcopy(IMAGES);images['core']['cold_engine_image_id']='sha256:'+'1'*64
        self.assertEqual(project_bom(BOM,images)['images']['core']['engine_image_id'],'sha256:'+'1'*64)
    def test_missing_role(self):
        images=copy.deepcopy(IMAGES);del images['enterprise-browser']
        with self.assertRaisesRegex(ValueError,'coverage'): project_bom(BOM,images)
    def test_changed_signed_row(self):
        images=copy.deepcopy(IMAGES);images['core']['reference']='foreign'
        with self.assertRaisesRegex(ValueError,'receipt differs'): project_bom(BOM,images)
    def test_valid_config(self): verify_config(fixture_config(),BASE,BUNDLE,PROJECT)
    def test_public_gamma(self):
        cfg=fixture_config();cfg['services']['gamma']['ports'][0]['host_ip']='0.0.0.0'
        with self.assertRaisesRegex(ValueError,'gamma exposure'): verify_config(cfg,BASE,BUNDLE,PROJECT)
    def test_foreign_bind(self):
        cfg=fixture_config();cfg['services']['postgres']['volumes'][1]['source']='/etc/passwd'
        with self.assertRaisesRegex(ValueError,'unexpected mount'): verify_config(cfg,BASE,BUNDLE,PROJECT)
    def test_privileged_worker(self):
        cfg=fixture_config();cfg['services']['worker']['privileged']=True
        with self.assertRaisesRegex(ValueError,'unsafe service'): verify_config(cfg,BASE,BUNDLE,PROJECT)
    def test_external_volume(self):
        cfg=fixture_config();cfg['volumes']['gamma-audit']['external']=True
        with self.assertRaisesRegex(ValueError,'foreign resource'): verify_config(cfg,BASE,BUNDLE,PROJECT)
    def test_backend_not_internal(self):
        cfg=fixture_config();cfg['networks']['backend']['internal']=False
        with self.assertRaisesRegex(ValueError,'network scope'): verify_config(cfg,BASE,BUNDLE,PROJECT)
    def test_foreign_container(self):
        def docker(*args):
            if args[:2]==('container','ls'): return 'a'*64
            return json.dumps([{'Id':'a'*64,'Config':{'Labels':{'com.docker.compose.project':'foreign'}}}])
        with self.assertRaisesRegex(ValueError,'foreign container'): project_inventory(docker,PROJECT,BASE)

if __name__=='__main__': unittest.main(verbosity=2)
