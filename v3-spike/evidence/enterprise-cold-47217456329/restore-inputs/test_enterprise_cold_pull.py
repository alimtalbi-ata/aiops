import copy
import json
import unittest
from pathlib import Path
from unittest.mock import Mock
import zipfile
from enterprise_cold_pull import cold_pull, expected_images, verify_local, SCOPES, SOURCE

with zipfile.ZipFile(Path(__file__).parent/'github-actions-artifact-15781106658.zip') as archive:
    BOM=json.loads(archive.read('image-bom.json'))
REG='sha256:'+'f'*64


class PullTests(unittest.TestCase):
    def fake(self, mutation=None, extra=False, initial_extra=False):
        rows={r['reference']:(role,r) for role,r in BOM['images'].items()}
        local={}; calls=[]
        def docker(*args):
            calls.append(args)
            if args[:2]==('image','ls'):
                ids={REG}|{x['Id'] for x in local.values()}
                if initial_extra or (extra and local): ids.add('sha256:'+'0'*64)
                return '\n'.join(sorted(ids))
            ref=args[-1]; role,row=rows[ref]
            if args[0]=='pull':
                info={'Os':'linux','Architecture':'amd64','RepoDigests':[ref],'Id':row['engine_image_id'],'Config':{'Labels':{'org.opencontainers.image.revision':SOURCE,'io.aiops.scope':SCOPES.get(role,'')}}}
                if mutation: mutation(role,info)
                local[ref]=info
                return ''
            if args[:2]==('image','inspect'): return json.dumps([local[ref]])
            self.fail('unexpected Docker operation')
        return docker,calls,lambda ref:rows[ref][1]['config_digest']

    def test_exact_signed_bom_and_all_references(self):
        docker,calls,config=self.fake(); guard=Mock()
        result=cold_pull(docker,guard,config,BOM,REG)
        self.assertEqual(len(result),13)
        self.assertEqual(len([c for c in calls if c[0]=='pull']),13)
        self.assertTrue(all(c[1:3]==('--platform','linux/amd64') for c in calls if c[0]=='pull'))
        self.assertEqual(len({r['cold_engine_image_id'] for r in result.values()}),12)
        self.assertGreaterEqual(guard.call_count,40)
    def test_foreign_bom_before_mutation(self):
        bom=copy.deepcopy(BOM);bom['source_sha']='0'*40;docker=Mock()
        with self.assertRaisesRegex(ValueError,'foreign BOM'): cold_pull(docker,Mock(),Mock(),bom,REG)
        docker.assert_not_called()
    def test_wrong_role_reference(self):
        bom=copy.deepcopy(BOM);bom['images']['worker']['reference']=bom['images']['core']['reference']
        with self.assertRaisesRegex(ValueError,'invalid image reference'): expected_images(bom)
    def test_initial_inventory_refused(self):
        docker,calls,config=self.fake(initial_extra=True)
        with self.assertRaisesRegex(ValueError,'initial image inventory'): cold_pull(docker,Mock(),config,BOM,REG)
        self.assertFalse(any(c[0]=='pull' for c in calls))
    def test_foreign_digest_refused(self):
        docker,_,config=self.fake(lambda role,info:info.update(RepoDigests=[]))
        with self.assertRaisesRegex(ValueError,'reference/platform mismatch'): cold_pull(docker,Mock(),config,BOM,REG)
    def test_config_mismatch(self):
        docker,_,_=self.fake()
        with self.assertRaisesRegex(ValueError,'config mismatch'): cold_pull(docker,Mock(),lambda ref:'sha256:'+'0'*64,BOM,REG)
    def test_appliance_label_mismatch(self):
        def mutate(role,info):
            if role=='enterprise-owner': info['Config']['Labels']['io.aiops.scope']='foreign'
        docker,_,config=self.fake(mutate)
        with self.assertRaisesRegex(ValueError,'appliance identity mismatch'): cold_pull(docker,Mock(),config,BOM,REG)
    def test_unexpected_image_after_pull(self):
        docker,_,config=self.fake(extra=True)
        with self.assertRaisesRegex(ValueError,'final image inventory'): cold_pull(docker,Mock(),config,BOM,REG)
    def test_guard_refusal_before_mutation(self):
        docker=Mock()
        with self.assertRaisesRegex(ValueError,'daemon changed'): cold_pull(docker,Mock(side_effect=ValueError('daemon changed')),Mock(),BOM,REG)
        docker.assert_not_called()

if __name__=='__main__': unittest.main(verbosity=2)
