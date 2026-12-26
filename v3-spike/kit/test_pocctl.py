"""Offline command contract tests. Real service qualification lives in CI."""
import hashlib
import io
from contextlib import redirect_stdout, redirect_stderr
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from unittest.mock import patch
from pocctl import Lifecycle, BASE, main


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.calls = []
        self.preflights = []
        self.fail_list = False
        self.health_state = 'healthy'
        self.ctl = Lifecycle(self.root, env={'DOCKER_HOST': 'test', 'COMPOSE_FILE': 'foreign',
            'COMPOSE_PROFILES': 'foreign', 'V3_DB_PASSWORD': 'foreign', 'V3_LAB_TOKEN': 'foreign'},
            run=self.run_fake, preflight=lambda root, **kw: self.preflights.append((root, kw)))

    def seed(self):
        envfile = self.root / 'poc.env'
        envfile.write_text('V3_DB_PASSWORD=' + 'a'*48 + '\nV3_LAB_TOKEN=' + 'b'*64 + '\n')
        envfile.chmod(0o600)

    def run_fake(self, args, **kw):
        self.calls.append((args, dict(kw['env'])))
        if args[0] == 'bash':
            self.seed()
        elif 'pg_dump' in args:
            kw['stdout'].write(b'PGDMP-test-fixture')
        elif 'pg_restore' in args:
            self.assertEqual(kw['stdin'].read(), b'PGDMP-test-fixture')
            if self.fail_list:
                raise subprocess.CalledProcessError(1, args)
        elif 'ps' in args:
            return subprocess.CompletedProcess(args, 0, stdout='a'*64+'\n')
        elif 'inspect' in args:
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps({
                'Status': 'running', 'Health': {'Status': self.health_state}}) + ' ' + json.dumps(self.ctl.project))
        return subprocess.CompletedProcess(args, 0)

    def test_install_once_and_sanitized_environment(self):
        self.assertEqual(self.preflights[0][0], self.root)
        env = self.preflights[0][1]['env']
        for name in ('COMPOSE_FILE', 'COMPOSE_PROFILES', 'V3_DB_PASSWORD', 'V3_LAB_TOKEN'):
            self.assertNotIn(name, env)
        self.ctl.install()
        with self.assertRaises(ValueError):
            self.ctl.install()
        self.assertEqual(len(self.calls), 1)

    def test_start_never_builds_or_seeds_stop_never_deletes(self):
        self.seed()
        self.ctl.start()
        self.ctl.stop()
        start, stop = (a for a, _ in self.calls)
        self.assertIn('--no-build', start)
        self.assertEqual(start[start.index('--pull')+1], 'never')
        self.assertIn('stop', stop)
        self.assertIn('orchestration', stop)
        self.assertNotIn('down', stop)
        self.assertNotIn('-v', stop)

    def collision(self):
        return ('Error response from daemon: failed to set up container networking: '
                'driver failed programming external connectivity on endpoint '
                f'{self.ctl.project}-policy-1 ({"a"*64}): '
                'error while calling RootlessKit PortManager.AddPort(): '
                'listen tcp4 127.0.0.1:32772: bind: address already in use')

    def test_start_retries_only_project_loopback_bind_without_cleanup(self):
        self.seed()
        failure = subprocess.CalledProcessError(1, 'compose', stderr='private output\n'+self.collision()+'\n')
        with patch.object(self.ctl, 'run', side_effect=[failure, None]) as run, \
                patch('pocctl.time.sleep') as delay, \
                patch('pocctl.time.monotonic', side_effect=[0, 10, 11]), \
                redirect_stderr(io.StringIO()) as err:
            self.ctl.start()
        self.assertEqual(run.call_count, 2)
        delay.assert_called_once_with(1)
        self.assertNotIn('private output', err.getvalue())
        first, second = run.call_args_list
        self.assertEqual(first.args, second.args)
        self.assertEqual(first.args[0], self.ctl.base + [
            'up', '-d', '--no-build', '--pull', 'never', '--wait', '--wait-timeout', '300'])
        self.assertEqual(second.kwargs['timeout'], 349)
        for call in run.call_args_list:
            self.assertTrue(call.kwargs['check'])
            self.assertEqual(call.kwargs['stderr'], subprocess.PIPE)
            self.assertTrue(call.kwargs['text'])

    def test_start_propagates_second_collision(self):
        self.seed()
        failure = subprocess.CalledProcessError(1, 'compose', stderr=self.collision())
        with patch.object(self.ctl, 'run', side_effect=failure) as run, \
                patch('pocctl.time.sleep'), redirect_stderr(io.StringIO()), \
                self.assertRaises(subprocess.CalledProcessError):
            self.ctl.start()
        self.assertEqual(run.call_count, 2)

    def test_start_no_retry_for_unrelated_errors_profiles_or_late_collision(self):
        self.seed()
        line = self.collision()
        for error, orchestration, elapsed in (
            (line.replace(self.ctl.project, 'other'), False, 0),
            (line.replace('policy-1', 'postgres-1'), False, 0),
            (line.replace('127.0.0.1', '0.0.0.0'), False, 0),
            (line.replace('32772', '18080'), False, 0),
            (line.replace('address already in use', 'permission denied'), False, 0),
            (line+'\nservice unhealthy', False, 0),
            ('address already in use', False, 0),
            (None, False, 0), (line, True, 0), (line, False, 61),
        ):
            self.ctl.orchestration = orchestration
            failure = subprocess.CalledProcessError(1, 'compose', stderr=error)
            with self.subTest(error=error, orchestration=orchestration, elapsed=elapsed), \
                    patch.object(self.ctl, 'run', side_effect=failure) as run, \
                    patch('pocctl.time.monotonic', side_effect=[0, elapsed]), \
                    patch('pocctl.time.sleep') as delay:
                with self.assertRaises(subprocess.CalledProcessError):
                    self.ctl.start()
                self.assertEqual(run.call_count, 1)
                delay.assert_not_called()

    def test_health_refuses_unhealthy_service(self):
        self.seed()
        report = self.ctl.health()
        self.assertEqual(report['services'], dict.fromkeys(BASE, 'healthy'))
        self.assertFalse(report['gamma_qualified'])
        self.health_state = 'unhealthy'
        with self.assertRaises(ValueError):
            self.ctl.health()

    def test_backup_verified_archive_and_failed_list_no_publication(self):
        self.seed()
        result = self.ctl.backup()
        path = Path(result['archive'])
        self.assertEqual(path.read_bytes(), b'PGDMP-test-fixture')
        self.assertEqual(result['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertFalse(result['restore_tested'])
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        self.fail_list = True
        with self.assertRaises(subprocess.CalledProcessError):
            self.ctl.backup()
        self.assertEqual(list(path.parent.iterdir()), [path])

    def test_missing_or_public_credentials_fail_before_docker(self):
        with self.assertRaises(OSError):
            self.ctl.start()
        self.seed()
        (self.root / 'poc.env').chmod(0o644)
        with self.assertRaises(ValueError):
            self.ctl.start()
        self.assertEqual(self.calls, [])

    def test_guarded_gamma_never_falls_back_to_legacy(self):
        self.seed()
        (self.root / 'collector-control').mkdir()
        for bad in (None, 7770, 7777, 7790, 80):
            with self.assertRaises(ValueError):
                self.ctl.gamma(port=bad)
        self.assertEqual(self.calls, [])
        self.ctl.gamma(port=18081)
        args, env = self.calls[-1]
        self.assertEqual(args[-1], '--guarded-collector')
        self.assertEqual(env['V3_GUARDED_GAMMA_PORT'], '18081')


    def test_capacity_check_normalizes_only_and_redacts_credentials(self):
        from test_capacity_profile_contract import graph
        from capacity_profile_contract import ROLES
        self.seed()
        self.ctl.orchestration = True
        self.ctl.env['V3_CAPACITY_ISSUER_TOKEN'] = 'foreign'
        def normalize(args, **kw):
            self.calls.append((args, dict(kw['env'])))
            self.assertEqual(args[-4:], ['orchestration','config','--format','json'])
            self.assertIn('compose.capacity-lab.yml',args[args.index('--profile')-1])
            self.assertTrue(kw['capture_output'])
            value=graph(str(self.root))
            p,w=value['services']['policy']['environment'],value['services']['worker']['environment']
            for role in ROLES:
                key='V3_CAPACITY_'+role+'_TOKEN'
                token=kw['env'][key]
                self.assertRegex(token,r'^[a-f0-9]{64}$')
                (w if role=='ACTIVITY' else p)[key]=token
                if role=='READBACK':w[key]=token
            return subprocess.CompletedProcess(args,0,stdout=json.dumps(value))
        self.ctl.run=normalize
        before=(self.root/'poc.env').read_bytes()
        result=self.ctl.capacity_check()
        self.assertEqual(result['result'],'PASS')
        self.assertFalse(result['runtime_qualified'])
        self.assertFalse(result['credentials_persisted'])
        self.assertFalse(result['services_started'])
        self.assertEqual(result['actions_submitted'],0)
        self.assertEqual(len(self.calls),1)
        self.assertEqual((self.root/'poc.env').read_bytes(),before)
        self.assertFalse((self.root/'policy-capacity').exists())
        self.assertEqual(self.ctl.env['V3_CAPACITY_ISSUER_TOKEN'],'foreign')
        for role in ROLES:
            self.assertNotIn(self.calls[0][1]['V3_CAPACITY_'+role+'_TOKEN'],json.dumps(result))

    def test_capacity_check_refuses_missing_profile_and_symlink(self):
        self.seed()
        with self.assertRaises(ValueError):self.ctl.capacity_check()
        self.ctl.orchestration=True
        (self.root/'policy-capacity').symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):self.ctl.capacity_check()
        self.assertEqual(self.calls,[])

    def test_capacity_prepare_stopped_project_and_no_start(self):
        from test_capacity_profile_contract import graph
        from capacity_profile_contract import ROLES
        from pocctl import ORCHESTRATION
        self.seed();self.ctl.orchestration=True
        ids={format(i+1,'064x'):name for i,name in enumerate(BASE+ORCHESTRATION)}
        def fake(args,**kw):
            self.calls.append((args,dict(kw['env'])))
            if 'ps' in args:return subprocess.CompletedProcess(args,0,stdout='\n'.join(ids))
            if 'inspect' in args:
                return subprocess.CompletedProcess(args,0,stdout=json.dumps(['exited',self.ctl.project,ids[args[-1]]]))
            self.assertIn('config',args)
            g=graph(str(self.root))
            p,w=g['services']['policy']['environment'],g['services']['worker']['environment']
            for role in ROLES:
                key='V3_CAPACITY_'+role+'_TOKEN'
                (w if role=='ACTIVITY' else p)[key]=kw['env'][key]
                if role=='READBACK':w[key]=kw['env'][key]
            return subprocess.CompletedProcess(args,0,stdout=json.dumps(g))
        self.ctl.run=fake
        report=self.ctl.capacity_prepare()
        self.assertEqual(report['roles_prepared'],5)
        self.assertFalse(report['services_started'])
        marker=self.root/'capacity.env'
        values=dict(x.split('=',1) for x in marker.read_text().splitlines())
        self.assertEqual(len(set(values.values())),5)
        self.assertEqual(marker.stat().st_mode & 0o777,0o600)
        self.assertEqual((self.root/'policy-capacity').stat().st_mode & 0o777,0o700)
        for token in values.values():self.assertNotIn(token,json.dumps(report))
        status=self.ctl.capacity_status()
        self.assertTrue(status['credentials_reused'])
        self.assertEqual(status['stopped_services'],9)
        self.assertEqual(dict(x.split('=',1) for x in marker.read_text().splitlines()),values)
        for k,v in values.items():self.assertEqual(self.calls[-1][1][k],v)
        calls=len(self.calls)
        with self.assertRaises(ValueError):self.ctl.capacity_prepare()
        with self.assertRaises(ValueError):self.ctl.start()
        with self.assertRaises(ValueError):self.ctl.gamma(provision=True)
        self.assertEqual(len(self.calls),calls)
        marker.write_text('broken')
        with self.assertRaises(ValueError):self.ctl.capacity_status()
        self.assertEqual(len(self.calls),calls)

    def test_capacity_prepare_refuses_running_project(self):
        from pocctl import ORCHESTRATION
        self.seed();self.ctl.orchestration=True
        ids=[format(i+1,'064x') for i in range(len(BASE+ORCHESTRATION))]
        def fake(args,**kw):
            if 'ps' in args:return subprocess.CompletedProcess(args,0,stdout='\n'.join(ids))
            return subprocess.CompletedProcess(args,0,stdout=json.dumps(['running',self.ctl.project,'core']))
        self.ctl.run=fake
        with self.assertRaises(ValueError):self.ctl.capacity_prepare()
        self.assertFalse((self.root/'capacity.env').exists())
        self.assertFalse((self.root/'policy-capacity').exists())

    def test_capacity_up_preserves_existing_services_and_classifies_failure(self):
        from pocctl import CapacityActivationError
        calls=[]
        def run(args,**kw):
            calls.append(args)
            return subprocess.CompletedProcess(args,0,stdout='',stderr='')
        self.ctl.run=run
        self.ctl._capacity_up(['docker','compose'],{},'DATABASES',('postgres','temporal-postgres'))
        self.assertIn('--no-recreate',calls[-1])
        self.assertNotIn('--force-recreate',calls[-1])
        self.ctl._capacity_up(['docker','compose'],{},'POLICY_WORKER',('policy','worker'),recreate=True)
        self.assertEqual(calls[-1][-2:],['policy','worker'])
        self.assertIn('--force-recreate',calls[-1])
        self.assertIn('--no-deps',calls[-1])
        self.assertIn('--no-build',calls[-1])
        def fail(args,**kw):
            raise subprocess.CalledProcessError(1,args,stderr='port is already allocated private-secret')
        self.ctl.run=fail
        with self.assertRaisesRegex(CapacityActivationError,'^CAPACITY_CONSOLE_PORT_COLLISION$'):
            self.ctl._capacity_up(['docker','compose'],{},'CONSOLE',('temporal-ui',))

    def test_capacity_resume_requires_verified_activation(self):
        self.seed();self.ctl.orchestration=True
        with self.assertRaises(OSError):self.ctl.capacity_resume()
        self.assertEqual(self.calls,[])
        with patch('pocctl.Lifecycle',autospec=True) as lifecycle, redirect_stdout(io.StringIO()) as out:
            lifecycle.return_value.capacity_resume.return_value={'result':'PASS','actions_submitted':0}
            self.assertEqual(main(['capacity-resume','--orchestration','--root',str(self.root)]),0)
            lifecycle.return_value.capacity_resume.assert_called_once_with()
            self.assertEqual(json.loads(out.getvalue())['actions_submitted'],0)

    def test_capacity_reopen_requires_first_verified_resume(self):
        self.seed();self.ctl.orchestration=True
        for name in ('capacity.env','capacity-activation.pending','capacity-activation.verified.json'):
            path=self.root/name;path.write_text('{}');path.chmod(0o600)
        (self.root/'policy-capacity').mkdir(mode=0o700)
        with self.assertRaises(OSError):self.ctl.capacity_reopen()
        self.assertEqual(self.calls,[])
        (self.root/'capacity-reopen.pending').write_text('{}')
        with self.assertRaises(ValueError):self.ctl.capacity_reopen()
        self.assertEqual(self.calls,[])
        with patch('pocctl.Lifecycle',autospec=True) as lifecycle, redirect_stdout(io.StringIO()) as out:
            lifecycle.return_value.capacity_reopen.return_value={'result':'PASS','actions_submitted':0}
            self.assertEqual(main(['capacity-reopen','--orchestration','--root',str(self.root)]),0)
            lifecycle.return_value.capacity_reopen.assert_called_once_with()
            self.assertEqual(json.loads(out.getvalue())['actions_submitted'],0)

    def test_capacity_start_cli_dispatch_and_replay_guard(self):
        with patch('pocctl.Lifecycle',autospec=True) as lifecycle, redirect_stdout(io.StringIO()) as out:
            lifecycle.return_value.capacity_start.return_value={'result':'PASS','actions_submitted':0}
            self.assertEqual(main(['capacity-start','--orchestration','--root',str(self.root)]),0)
            lifecycle.return_value.capacity_start.assert_called_once_with()
            self.assertEqual(json.loads(out.getvalue())['actions_submitted'],0)
        self.seed();self.ctl.orchestration=True
        (self.root/'capacity-activation.pending').touch()
        with self.assertRaises(ValueError):self.ctl.capacity_start()
        with self.assertRaises(ValueError):self.ctl.capacity_status()
        self.assertEqual(self.calls,[])

    def test_capacity_cli_success_dispatches_to_capacity_check(self):
        receipt = {'result': 'PASS', 'runtime_qualified': False,
                   'services_started': False, 'actions_submitted': 0}
        with patch('pocctl.Lifecycle', autospec=True) as lifecycle, redirect_stdout(io.StringIO()) as out:
            lifecycle.return_value.capacity_check.return_value = receipt
            self.assertEqual(main(['capacity-check', '--root', str(self.root), '--orchestration']), 0)
            lifecycle.assert_called_once_with(str(self.root), True)
            lifecycle.return_value.capacity_check.assert_called_once_with()
            self.assertEqual(json.loads(out.getvalue()), receipt)

    def test_capacity_cli_failure_is_redacted(self):
        with patch('pocctl.Lifecycle', autospec=True) as lifecycle, redirect_stderr(io.StringIO()) as err, redirect_stdout(io.StringIO()) as out:
            lifecycle.return_value.capacity_check.side_effect = ValueError('private credential data')
            self.assertEqual(main(['capacity-check', '--root', str(self.root), '--orchestration']), 2)
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(err.getvalue().strip(), 'POC command failed: ValueError')

    def test_capacity_cli_rejects_ambiguous_arguments(self):
        with patch('pocctl.Lifecycle') as lifecycle, redirect_stderr(io.StringIO()):
            for args in (['capacity-check'],['capacity-check','--orchestration','--port','18081']):
                with self.assertRaises(SystemExit) as exc:main(args)
                self.assertEqual(exc.exception.code,2)
            lifecycle.assert_not_called()

    def test_restore_check_delegates_to_existing_isolated_engine(self):
        self.seed()
        archive = 'poc-pg-20261128T123456123456Z.dump'
        receipt = {'result': 'PASS', 'active_database_restored': False,
                   'source_snapshot_match': 'NOT_RUN'}
        with patch('poc_restore_check.verify_restore', return_value=receipt) as verify:
            self.assertEqual(self.ctl.restore_check(archive, 'a'*64), receipt)
        args = verify.call_args.args
        self.assertIs(args[0], self.ctl)
        self.assertEqual(args[1:3], (archive, 'a'*64))
        self.assertEqual(args[3].__name__, 'snapshot')
        self.assertEqual(self.calls, [])

    def test_restore_check_missing_archive_fails_before_docker(self):
        self.seed()
        (self.root / 'backup').mkdir(mode=0o700)
        with self.assertRaises(OSError):
            self.ctl.restore_check('poc-pg-20261128T123456123456Z.dump', 'a'*64)
        self.assertEqual(self.calls, [])

    def test_restore_cli_requires_exact_arguments_before_lifecycle(self):
        valid = 'poc-pg-20261128T123456123456Z.dump'
        bad = [
            ['restore-check'],
            ['restore-check', '--archive', valid],
            ['restore-check', '--archive', '../'+valid, '--sha256', 'a'*64],
            ['restore-check', '--archive', valid, '--sha256', 'x'*64],
            ['restore-check', '--archive', valid, '--sha256', 'a'*64, '--port', '18081'],
            ['backup', '--archive', valid],
            ['health', '--sha256', 'a'*64],
        ]
        with patch('pocctl.Lifecycle') as lifecycle, redirect_stderr(io.StringIO()):
            for argv in bad:
                with self.subTest(argv=argv), self.assertRaises(SystemExit) as exc:
                    main(argv)
                self.assertEqual(exc.exception.code, 2)
            lifecycle.assert_not_called()

    def test_restore_cli_emits_existing_receipt_without_claiming_recovery(self):
        archive = 'poc-pg-20261128T123456123456Z.dump'
        receipt = {'result': 'PASS', 'active_database_restored': False,
                   'source_snapshot_match': 'NOT_RUN'}
        with patch('pocctl.Lifecycle') as lifecycle, redirect_stdout(io.StringIO()) as out:
            lifecycle.return_value.restore_check.return_value = receipt
            self.assertEqual(main(['restore-check', '--root', str(self.root),
                                   '--archive', archive, '--sha256', 'a'*64]), 0)
            lifecycle.assert_called_once_with(str(self.root), False)
            lifecycle.return_value.restore_check.assert_called_once_with(archive, 'a'*64)
            self.assertEqual(json.loads(out.getvalue()), receipt)

if __name__ == '__main__':
    unittest.main()
