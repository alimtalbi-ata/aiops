import io,sys,unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock,patch
from pocctl import main,CapacityActivationError
from capacity_client_demo import run_demo
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'qa'))
from capacity_client_runner import binding

class DemoTests(unittest.TestCase):
    def test_client_binding_rejects_ci_flags_wrong_source_and_root(self):
        env={'V3_ROOT':'/lab-state','V3_CLIENT_SOURCE_SHA':'a'*40,'V3_LAB_TOKEN':'b'*64,
             'AIOPS_INTERNAL_TOKEN':'b'*64,'AIOPS_LAB_AUTONOMY_PROFILE':'CAPACITY_DISPOSABLE_LAB_V1'}
        marker={'classification':'SOURCE_CLIENT_DEMO_ATTEMPTED','source_sha':'a'*40,'project':'aiops-v3-poc-'+'a'*12,
                'worker_image_id':'sha256:'+'c'*64,'runner_image_id':'sha256:'+'d'*64}
        self.assertEqual(binding(env,marker,'a'*40,'publish'),Path('/lab-state'))
        for extra in ({'GITHUB_ACTIONS':'true'},{'RUNNER_ENVIRONMENT':'github-hosted'},
                      {'GITHUB_SHA':'a'*40},{'V3_ROOT':'/tmp/other'},{'V3_CLIENT_SOURCE_SHA':'b'*40}):
            with self.assertRaises(ValueError):binding({**env,**extra},marker,'a'*40,'publish')
        with self.assertRaises(ValueError):binding(env,marker,'a'*40,'arbitrary')
    def test_host_rejects_ci_flags_before_docker(self):
        ctl=Mock();ctl.orchestration=True;ctl.env={'GITHUB_ACTIONS':'true'}
        with self.assertRaises(ValueError):run_demo(ctl)
        ctl.command.assert_not_called()
    def test_demo_failure_reports_only_fixed_phase(self):
        def fail(ctl,phase):
            phase[0]='PUBLISH'
            raise ValueError('secret token or captured provider response')
        with patch('capacity_client_demo._run_demo',side_effect=fail):
            with self.assertRaisesRegex(CapacityActivationError,'^CAPACITY_DEMO_PUBLISH$'):
                run_demo(Mock())
    def test_cli_dispatch(self):
        with patch('pocctl.Lifecycle',autospec=True) as ctl,redirect_stdout(io.StringIO()):
            ctl.return_value.capacity_demo.return_value={'result':'PASS'}
            self.assertEqual(main(['capacity-demo','--orchestration','--root','/tmp/lab']),0)
            ctl.return_value.capacity_demo.assert_called_once_with()

if __name__=='__main__':unittest.main()
