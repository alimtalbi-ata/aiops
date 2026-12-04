import io,sys,unittest,tempfile,json,subprocess
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock,patch
from pocctl import main,CapacityActivationError
from capacity_client_demo import run_demo
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'qa'))
from capacity_client_runner import binding

class DemoTests(unittest.TestCase):
    def test_oci_binding_is_explicit_and_bom_bound(self):
        marker={'classification':'OCI_CLIENT_DEMO_ATTEMPTED','source_sha':'a'*40,
                'project':'v3-capacity-oci-idle-ci','worker_image_id':'sha256:'+'c'*64,
                'runner_image_id':'sha256:'+'d'*64,'bom_sha256':'sha256:'+'e'*64}
        env={'V3_ROOT':'/lab-state','V3_CLIENT_SOURCE_SHA':'a'*40,'V3_LAB_TOKEN':'b'*64,
             'AIOPS_INTERNAL_TOKEN':'b'*64,'AIOPS_LAB_AUTONOMY_PROFILE':'CAPACITY_DISPOSABLE_LAB_V1',
             'V3_CLIENT_BOM_SHA256':marker['bom_sha256']}
        self.assertEqual(binding(env,marker,'a'*40,'publish'),Path('/lab-state'))
        for changed in ({'V3_CLIENT_BOM_SHA256':'sha256:'+'f'*64},{'GITHUB_ACTIONS':'true'}):
            with self.assertRaises(ValueError):binding({**env,**changed},marker,'a'*40,'publish')
        for change in ({'project':'aiops-v3-poc-'+'a'*12},{'source_sha':'f'*40}):
            with self.assertRaises(ValueError):binding(env,{**marker,**change},'a'*40,'readback')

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
    def test_concurrent_source_and_oci_publish_readback_has_no_dispatch(self):
        from capacity_client_runner import campaign_options
        fn=Mock()
        env={"scope":"fixture"}
        options=campaign_options("publish",False,fn,env)
        options["batch_action"]([],Path("/fixture"))
        fn.assert_called_once_with([],Path("/fixture"),env=env)
        self.assertEqual(campaign_options("readback",False,fn,env),{})
        campaign_options("publish",True,fn,env)["batch_action"]([],Path("/fixture"))
        self.assertEqual(fn.call_count,2)
        self.assertEqual(campaign_options("readback",True,fn,env),{})

    def test_client_overlap_receipt(self):
        from copy import deepcopy
        from hashlib import sha256
        from capacity_client_demo import verify_concurrent_report
        # The host helper imports the existing vertical canonical digest.
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
        from enterprise_context import digest
        names=("workflow_started","activity_scheduled","activity_started","activity_completed","workflow_completed")
        cases=[];rows=[]
        for i in range(3):
            rid="RUN-"+str(i+1)*16
            case={"original_run_id":rid,"receipt_sha256":str(i+1)*64,"temporal":{"workflow_id":rid}}
            cases.append(case)
            rows.append({"run_id":rid,"receipt_sha256":case["receipt_sha256"],"history_sha256":digest(case["temporal"]),
                "event_time_ns":dict(zip(names,[str(1700000000000000000+x+i) for x in (0,10,20,60,90)]))})
        overlap={"classification":"TEMPORAL_SERVER_HISTORY_INTERVALS","runs":rows,"production_authorized":False,"worker_identity_attested":False,
                 "workflow":{"all_overlap_ns":88,"overlapping_pairs":3,"possible_pairs":3},
                 "activity":{"all_overlap_ns":38,"overlapping_pairs":3,"possible_pairs":3}}
        report={"dispatch_mode":"SHARED_OWNER_CONCURRENT_REAL_AI_PLANS","simultaneously_faulted_targets":3,
                "model_reviews_concurrent":False,"temporal_history_overlap_attested":True,"cases":cases,"temporal_overlap":overlap}
        self.assertEqual(verify_concurrent_report(report,{"temporal_overlap":overlap})["workflow_overlap_ns"],88)
        for mutate in (lambda r:r["temporal_overlap"]["workflow"].update(all_overlap_ns=99),
                       lambda r:r["temporal_overlap"]["runs"][0].update(history_sha256="f"*64),
                       lambda r:r.update(temporal_history_overlap_attested=False),
                       lambda r:r["temporal_overlap"]["runs"][1].update(run_id=rows[0]["run_id"])):
            bad=deepcopy(report);mutate(bad)
            with self.assertRaises(ValueError):verify_concurrent_report(bad)
        bad=deepcopy(overlap);bad["activity"]["all_overlap_ns"]=0
        with self.assertRaises(ValueError):verify_concurrent_report(report,{"temporal_overlap":bad})

    def test_client_source_archive_from_kit_workdir(self):
        import tarfile
        from capacity_client_demo import archive_client_source
        with tempfile.TemporaryDirectory() as tmp:
            repo=Path(tmp).resolve()
            def git(*args):
                return subprocess.run(['git','-C',str(repo),*args],check=True,
                                      capture_output=True,text=True,timeout=20).stdout.strip()
            git('init','-q')
            paths=('app/policy/example.py','v3-spike/vertical/example.py',
                   'v3-spike/qa/example.py','v3-spike/kit/capacity-client-lab.Dockerfile')
            for path in (*paths,'unrelated.txt'):
                f=repo/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_text('committed')
            git('add','.');git('-c','user.name=Test','-c','user.email=test@example.invalid',
                             'commit','-qm','fixture')
            sha=git('rev-parse','HEAD')
            (repo/paths[0]).write_text('working tree modification')
            (repo/'v3-spike/qa/untracked.py').write_text('untracked')
            ctl=Mock()
            ctl.command.side_effect=lambda args,**kw:subprocess.run(
                args,cwd=repo/'v3-spike/kit',check=True,**kw)
            with tempfile.TemporaryFile() as output:
                # The original call really fails under Lifecycle.command cwd.
                with self.assertRaises(subprocess.CalledProcessError):
                    ctl.command(['git','archive','--format=tar',sha,*paths],
                                stdout=output,stderr=subprocess.PIPE,timeout=20)
            with tempfile.TemporaryFile() as output,patch('capacity_client_demo.REPO',repo):
                archive_client_source(ctl,sha,output)
                with tarfile.open(fileobj=output,mode='r:') as tar:
                    self.assertEqual({m.name for m in tar.getmembers() if m.isfile()},set(paths))
                    self.assertTrue(all(tar.extractfile(p).read()==b'committed' for p in paths))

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
    def test_restart_failure_keeps_bounded_stage(self):
        def fail(ctl,phase):
            phase[0]='RESTART_REOPEN'
            raise CapacityActivationError('CAPACITY_RESUME_CORE_TEMPORAL_TIMEOUT')
        with patch('capacity_client_demo._run_demo',side_effect=fail):
            with self.assertRaisesRegex(CapacityActivationError,'^CAPACITY_DEMO_RESUME_CORE_TEMPORAL_TIMEOUT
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

    def test_client_phase_survives_compose_stderr(self):
        from poc_capacity_autonomy_smoke import client_failure_code
        code='CAPACITY_DEMO_RESTART'
        final='POC command failed: '+code
        self.assertEqual(client_failure_code(final+'\n'),code)
        self.assertEqual(client_failure_code('Container postgres Stopping\nsecret diagnostic\n'+final+'\n'),code)
        for raw in ('secret diagnostic',final+'\nextra',final+'\n'+final,
                    'POC command failed: CAPACITY_DEMO_secret', 'POC command failed: CAPACITY_DEMO_X password'):
            self.assertEqual(client_failure_code(raw),'CLIENT_DEMO_FAILED')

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
):
                run_demo(Mock())
        def unknown(ctl,phase):
            phase[0]='RESTART_REOPEN'
            raise CapacityActivationError('CAPACITY_UNEXPECTED')
        with patch('capacity_client_demo._run_demo',side_effect=unknown):
            with self.assertRaisesRegex(CapacityActivationError,'^CAPACITY_DEMO_RESTART_REOPEN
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

    def test_client_phase_survives_compose_stderr(self):
        from poc_capacity_autonomy_smoke import client_failure_code
        code='CAPACITY_DEMO_RESTART'
        final='POC command failed: '+code
        self.assertEqual(client_failure_code(final+'\n'),code)
        self.assertEqual(client_failure_code('Container postgres Stopping\nsecret diagnostic\n'+final+'\n'),code)
        for raw in ('secret diagnostic',final+'\nextra',final+'\n'+final,
                    'POC command failed: CAPACITY_DEMO_secret', 'POC command failed: CAPACITY_DEMO_X password'):
            self.assertEqual(client_failure_code(raw),'CLIENT_DEMO_FAILED')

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
):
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

    def test_client_phase_survives_compose_stderr(self):
        from poc_capacity_autonomy_smoke import client_failure_code
        code='CAPACITY_DEMO_RESTART'
        final='POC command failed: '+code
        self.assertEqual(client_failure_code(final+'\n'),code)
        self.assertEqual(client_failure_code('Container postgres Stopping\nsecret diagnostic\n'+final+'\n'),code)
        for raw in ('secret diagnostic',final+'\nextra',final+'\n'+final,
                    'POC command failed: CAPACITY_DEMO_secret', 'POC command failed: CAPACITY_DEMO_X password'):
            self.assertEqual(client_failure_code(raw),'CLIENT_DEMO_FAILED')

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
