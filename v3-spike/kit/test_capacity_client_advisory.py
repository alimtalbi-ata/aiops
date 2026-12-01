import unittest
from unittest.mock import Mock
from capacity_client_advisory import attest_providers,running_profile,SPECS

class ClientAdvisoryTests(unittest.TestCase):
    def config(self):
        return {r:{'endpoint':f'http://127.0.0.1:{port}/v1/chat/completions','model':spec[0]}
                for r,port,spec in zip(('analyst','critic'),(18134,18135),SPECS)}
    def test_exact_pinned_roles(self):
        verify=Mock(side_effect=lambda p,m,d:{'model':m,'manifest_sha256':d})
        receipt=attest_providers(self.config(),(18110,18111),attestor=verify)
        self.assertEqual(len(receipt),2)
        self.assertEqual([c.args for c in verify.call_args_list],[(18134,*SPECS[0]),(18135,*SPECS[1])])
    def test_reject_mismatch_before_metadata_calls(self):
        for mutation in ('wrong','collision','remote'):
            with self.subTest(mutation=mutation):
                config=self.config();verify=Mock()
                if mutation=='wrong':config['critic']['model']='wrong'
                if mutation=='remote':config['critic']['endpoint']='http://example.test:18135/v1/chat/completions'
                with self.assertRaises(ValueError):
                    attest_providers(config,(18135,) if mutation=='collision' else (),attestor=verify)
                verify.assert_not_called()
    def test_requires_orchestration_before_inspection(self):
        ctl=Mock();ctl.orchestration=False
        with self.assertRaises(ValueError):running_profile(ctl)
        ctl._capacity_inventory.assert_not_called()

if __name__=='__main__':unittest.main()
