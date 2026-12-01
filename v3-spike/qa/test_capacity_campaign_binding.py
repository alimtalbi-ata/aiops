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
    def test_ci_real_model_publish_passes_batch_transport_but_readback_does_not(self):
        import sys
        from types import SimpleNamespace
        env={'GITHUB_ACTIONS':'true','RUNNER_ENVIRONMENT':'github-hosted','V3_ROOT':'/tmp/aiops-v3-ci',
             'GITHUB_SHA':'a'*40,'V3_LAB_TOKEN':'b'*64}
        fn=lambda:None
        module=SimpleNamespace(run_action=fn,policy_readback=fn,prove_policy_denial=fn,run_actions=fn)
        with patch.dict('os.environ',env,clear=True),patch.dict(sys.modules,{'capacity_temporal_ci':module}),patch('multidomain_capacity_action_verify._campaign') as run:
            main('publish',None,orchestrated=True,real_ai=True)
            self.assertIs(run.call_args.kwargs['batch_action'],fn)
            main('readback','proof.json',orchestrated=True,real_ai=True)
            self.assertNotIn('batch_action',run.call_args.kwargs)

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
