"""CI wrapper and internal campaign binding contract; no runtime I/O in tests."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from multidomain_capacity_action_verify import main,_campaign

class BindingTests(unittest.TestCase):
    def test_existing_entrypoint_rejects_non_ci_and_wrong_root(self):
        for env in ({},{'GITHUB_ACTIONS':'true','RUNNER_ENVIRONMENT':'self-hosted','V3_ROOT':'/tmp/aiops-v3-ci'},
                    {'GITHUB_ACTIONS':'true','RUNNER_ENVIRONMENT':'github-hosted','V3_ROOT':'/tmp/other'}):
            with self.subTest(env=env),patch.dict('os.environ',env,clear=True),patch('multidomain_capacity_action_verify._campaign') as run:
                with self.assertRaises(ValueError):main('publish',None)
                run.assert_not_called()
    def test_ci_binding_forwarded_explicitly(self):
        env={'GITHUB_ACTIONS':'true','RUNNER_ENVIRONMENT':'github-hosted','V3_ROOT':'/tmp/aiops-v3-ci',
             'GITHUB_SHA':'a'*40,'V3_LAB_TOKEN':'b'*64}
        with patch.dict('os.environ',env,clear=True),patch('multidomain_capacity_action_verify._campaign',return_value={'result':'fixture'}) as run:
            self.assertEqual(main('publish','fixture.json'),{'result':'fixture'})
            run.assert_called_once_with('publish','fixture.json',clock_root=Path('/tmp/aiops-v3-ci'),
                source_sha='a'*40,token='b'*64,orchestrated=False,real_ai=False,transport=None)
    def test_invalid_engine_inputs_refused_before_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            valid=dict(clock_root=Path(tmp).resolve(),source_sha='a'*40,token='b'*64,
                       orchestrated=True,real_ai=True,transport=(lambda:None,)*3)
            for change in ({'source_sha':'main'},{'token':'short'},{'clock_root':Path('relative')},
                           {'transport':None},{'transport':(lambda:None,)},{'orchestrated':False},
                           {'real_ai':1},{}):
                with self.subTest(change=change),patch('multidomain_capacity_action_verify.create_and_persist') as publish:
                    with self.assertRaises(ValueError):_campaign('publish',None,**{**valid,**change})
                    publish.assert_not_called()

if __name__=='__main__':unittest.main()
