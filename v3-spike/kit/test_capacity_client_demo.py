import io,sys,unittest,tempfile,json,subprocess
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
    def test_script_entrypoint_preserves_helper_error_identity(self):
        # Exercise the actual __main__ path, not only imported main().
        # The daemon and helper are stubs; no real Docker or secrets involved.
        code="""import runpy,sys,types
from pathlib import Path
sys.path.insert(0,sys.argv[1])
root=sys.argv[2]
preflight=types.ModuleType('rootless_preflight')
preflight.source_daemon_preflight=lambda *args,**kwargs:None
preflight.validate_root=lambda value:Path(value)
sys.modules['rootless_preflight']=preflight
helper=types.ModuleType('capacity_client_demo')
def run_demo(ctl):
    from pocctl import CapacityActivationError
    raise CapacityActivationError('CAPACITY_DEMO_PUBLISH_INSPECT')
helper.run_demo=run_demo
sys.modules['capacity_client_demo']=helper
script=str(Path(sys.argv[1])/'pocctl.py')
sys.argv=[script,'capacity-demo','--orchestration','--root',root]
runpy.run_path(script,run_name='__main__')
"""
        with tempfile.TemporaryDirectory() as tmp:
            result=subprocess.run([sys.executable,'-c',code,str(Path(__file__).resolve().parent),tmp],
                                  capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,2)
        self.assertEqual(result.stderr,'POC command failed: CAPACITY_DEMO_PUBLISH_INSPECT\n')
        self.assertEqual(result.stdout,'')

    def test_checkpoint_retained_without_claiming_autonomy(self):
        from poc_capacity_start_smoke import preserve_pre_action
        source='a'*40
        receipt={'result':'PASS','services_healthy':9,'containers_preserved':9,'actions_submitted':0}
        advisory={'source_sha':source,'result':'PASS','action_attempts':0,'worker_submissions':0,
                  'launcher_reopen_verified':True,'review_id':'AI-'+'b'*32,'review_sha256':'c'*64,
                  'decision_sha256':'d'*64,'run_ids':['RUN-'+'A'*16],'evidence_count':6,
                  'untrusted_extra':'not exported'}
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'proof.json'
            result=preserve_pre_action(p,source,receipt,receipt,advisory)
            self.assertEqual(json.loads(p.read_text()),result)
            self.assertEqual(p.stat().st_mode&0o777,0o600)
            self.assertFalse(result['autonomy_qualified'])
            self.assertNotIn('untrusted_extra',result)
            with self.assertRaises(FileExistsError):preserve_pre_action(p,source,receipt,receipt,advisory)
            with self.assertRaises(ValueError):
                preserve_pre_action(Path(tmp)/'bad.json',source,receipt,receipt,{**advisory,'action_attempts':1})
            self.assertFalse((Path(tmp)/'bad.json').exists())
    def test_cli_dispatch(self):
        with patch('pocctl.Lifecycle',autospec=True) as ctl,redirect_stdout(io.StringIO()):
            ctl.return_value.capacity_demo.return_value={'result':'PASS'}
            self.assertEqual(main(['capacity-demo','--orchestration','--root','/tmp/lab']),0)
            ctl.return_value.capacity_demo.assert_called_once_with()

if __name__=='__main__':unittest.main()
