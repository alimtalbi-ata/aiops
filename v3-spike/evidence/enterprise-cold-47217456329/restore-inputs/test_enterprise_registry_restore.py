import copy
import unittest
from unittest.mock import patch, Mock
from pathlib import Path
from enterprise_registry_restore import verify_registry, checked_mutation, restore, TRUST, SCOPE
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
if __name__=='__main__': unittest.main(verbosity=2)
