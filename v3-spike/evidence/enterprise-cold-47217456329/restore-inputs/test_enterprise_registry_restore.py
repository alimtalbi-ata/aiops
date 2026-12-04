import copy
import json
import unittest
from unittest.mock import patch, Mock
from pathlib import Path
from enterprise_registry_restore import verify_registry, checked_mutation, restore, TRUST, SCOPE, temporary_registry, DockerFailure, error_categories
CID='a'*64
IMAGE='sha256:'+'b'*64
NAME='v3-enterprise-restore-test'
SESSION='test'
ROW={'Id':CID,'Name':'/'+NAME,'Image':IMAGE,'Config':{'Image':TRUST['registry'],'Labels':{'io.aiops.scope':SCOPE,'io.aiops.restore-session':SESSION}},'HostConfig':{'Privileged':False,'Binds':None,'Devices':None,'NetworkMode':'bridge','PortBindings':{'5000/tcp':[{'HostIp':'127.0.0.1','HostPort':'15080'}]}},'Mounts':[{'Type':'volume','Destination':'/var/lib/registry'}],'State':{'Running':True}}
class RestoreTests(unittest.TestCase):
    def check(self,row): verify_registry(row,CID,NAME,IMAGE,SESSION)
    def test_exact_registry(self): self.check(ROW)
    def test_changed_id(self):
        row=copy.deepcopy(ROW);row['Id']='c'*64
        with self.assertRaisesRegex(ValueError,'identity mismatch'): self.check(row)
    def test_changed_session(self):
        row=copy.deepcopy(ROW);row['Config']['Labels']['io.aiops.restore-session']='other'
        with self.assertRaisesRegex(ValueError,'ownership mismatch'): self.check(row)
    def test_public_port(self):
        row=copy.deepcopy(ROW);row['HostConfig']['PortBindings']['5000/tcp'][0]['HostIp']='0.0.0.0'
        with self.assertRaisesRegex(ValueError,'exposure mismatch'): self.check(row)
    def test_bind_mount(self):
        row=copy.deepcopy(ROW);row['Mounts'][0]['Type']='bind'
        with self.assertRaisesRegex(ValueError,'storage mismatch'): self.check(row)
    def test_privileged(self):
        row=copy.deepcopy(ROW);row['HostConfig']['Privileged']=True
        with self.assertRaisesRegex(ValueError,'unsafe registry'): self.check(row)
    def test_before_after(self):
        order=[]; self.assertEqual(checked_mutation(lambda:order.append('guard'),lambda:order.append('operation') or 7),7);self.assertEqual(order,['guard','operation','guard'])
    def test_guard_refusal(self):
        operation=Mock()
        with self.assertRaises(ValueError): checked_mutation(Mock(side_effect=ValueError('bad daemon')),operation)
        operation.assert_not_called()
    def test_root_refusal_before_input(self):
        with patch('enterprise_registry_restore.os.getuid',return_value=0),patch('enterprise_registry_restore.verified_inputs') as inputs:
            with self.assertRaisesRegex(ValueError,'ROOT_USER_REFUSED'): restore(*([Path('/tmp/not-used')]*4))
            inputs.assert_not_called()
    def test_sanitized_error_categories(self):
        failure=DockerFailure('container_start',125,b'OCI runtime create failed: cgroup permission denied; secret=private')
        self.assertEqual(failure.categories,['CGROUP','OCI_RUNTIME','PERMISSION'])
        self.assertNotIn('private',str(failure))
        self.assertEqual(error_categories(b'secret=private'),['UNCLASSIFIED'])
        self.assertEqual(error_categories(b'port is already allocated'),['PORT_BIND'])

    def fake_registry(self, fail_start=False, foreign=False):
        row=copy.deepcopy(ROW);row['State']['Running']=False
        calls=[]
        def docker(*args):
            calls.append(args)
            if args[:2]==('container','create'): return CID
            if args[:2]==('container','inspect'): return json.dumps([row])
            if args[:2]==('container','start'):
                if foreign: row['Config']['Labels']['io.aiops.restore-session']='foreign'
                if fail_start: raise DockerFailure('container_start',125,b'failed to bind port')
                row['State']['Running']=True
                return CID
            if args[:2]==('container','rm'): return CID
            self.fail('unexpected Docker operation')
        return docker,calls

    def test_create_start_and_cleanup(self):
        docker,calls=self.fake_registry()
        with temporary_registry(docker,lambda:None,NAME,IMAGE,SESSION) as (cid,owned):
            self.assertEqual(cid,CID);owned()
        self.assertEqual([x[:2] for x in calls if x[1]!='inspect'],[('container','create'),('container','start'),('container','rm')])
        self.assertEqual(calls[-1],('container','rm','-f','-v',CID))

    def test_failed_start_cleans_only_owned_id(self):
        docker,calls=self.fake_registry(fail_start=True)
        with self.assertRaises(DockerFailure) as error:
            with temporary_registry(docker,lambda:None,NAME,IMAGE,SESSION): self.fail('yielded failed registry')
        self.assertEqual(error.exception.phase,'container_start')
        self.assertEqual(error.exception.categories,['PORT_BIND'])
        self.assertEqual(calls[-1],('container','rm','-f','-v',CID))

    def test_failed_start_foreign_ownership_refuses_cleanup(self):
        docker,calls=self.fake_registry(fail_start=True,foreign=True)
        with self.assertRaisesRegex(ValueError,'ownership mismatch') as error:
            with temporary_registry(docker,lambda:None,NAME,IMAGE,SESSION): self.fail('yielded failed registry')
        self.assertIsInstance(error.exception.__context__,DockerFailure)
        self.assertFalse(any(x[:2]==('container','rm') for x in calls))

    def test_invalid_create_id_refuses_start_and_cleanup(self):
        docker=Mock(return_value='not-an-id')
        with self.assertRaisesRegex(ValueError,'invalid registry container id'):
            with temporary_registry(docker,lambda:None,NAME,IMAGE,SESSION): self.fail('yielded invalid registry')
        self.assertEqual(docker.call_count,1)

    def test_stopped_registry_never_accepted_for_use(self):
        row=copy.deepcopy(ROW);row['State']['Running']=False
        verify_registry(row,CID,NAME,IMAGE,SESSION,False)
        with self.assertRaisesRegex(ValueError,'registry not running'): self.check(row)

if __name__=='__main__': unittest.main(verbosity=2)
