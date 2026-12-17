"""Executable source-built POC lifecycle, on a dedicated rootless daemon only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

from rootless_preflight import source_daemon_preflight, validate_root

HERE = Path(__file__).resolve().parent
BASE = ('postgres', 'core', 'twin', 'evidence', 'policy')
ORCHESTRATION = ('temporal-postgres', 'temporal', 'worker', 'temporal-ui')
GUARD_DIRS = ('collector-control', 'collector-authority', 'collector-witness')


def require(ok, message):
    if not ok:
        raise ValueError(message)


class CapacityActivationError(ValueError):
    """Fixed diagnostic codes; never embed subprocess output or credentials."""

    def __init__(self, code):
        if not re.fullmatch(r'CAPACITY_[A-Z0-9_]{1,80}',code):
            raise ValueError('invalid diagnostic code')
        super().__init__(code)


def private(path, directory=False):
    st = path.lstat()
    require((stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode))
            and st.st_uid == os.getuid() and not st.st_mode & 0o077
            and (directory or st.st_nlink == 1) and path.resolve(strict=True) == path,
            'private canonical POC path required')


class Lifecycle:
    def __init__(self, root, orchestration=False, *, env=None, run=subprocess.run,
                 preflight=source_daemon_preflight):
        self.root = validate_root(root)
        private(self.root, directory=True)
        self.env = {k: v for k, v in (os.environ if env is None else env).items()
                    if not k.startswith('COMPOSE_') and k not in ('V3_DB_PASSWORD', 'V3_LAB_TOKEN')}
        self.env['V3_ROOT'] = str(self.root)
        preflight(self.root, env=self.env)
        self.run = run
        self.orchestration = orchestration
        self.project = 'aiops-v3-poc-' + hashlib.sha256(str(self.root).encode()).hexdigest()[:12]
        self.envfile = self.root / 'poc.env'
        self.base = ['docker', 'compose', '--project-name', self.project,
                     '--env-file', str(self.envfile), '-f', str(HERE / 'compose.poc-source.yml')]

    def command(self, args, **kwargs):
        return self.run(args, env=self.env, cwd=HERE, check=True, **kwargs)

    def installed(self):
        private(self.envfile)
        require(re.fullmatch(r'V3_DB_PASSWORD=[a-f0-9]{48}\nV3_LAB_TOKEN=[a-f0-9]{64}\n',
                             self.envfile.read_text()), 'invalid POC credentials')

    def compose(self, args, *, all_profiles=False, **kwargs):
        self.installed()
        profile = ['--profile', 'orchestration'] if self.orchestration or all_profiles else []
        return self.command(self.base + profile + args, **kwargs)

    def install(self):
        require(not any((self.root / name).exists() or (self.root / name).is_symlink()
                        for name in ('poc.env', 'data', 'backup', 'capacity.env', 'policy-capacity', *GUARD_DIRS)),
                'install requires a fresh dedicated root; use start for existing data')
        if self.orchestration:
            self.env['COMPOSE_PROFILES'] = 'orchestration'
        try:
            self.command(['bash', str(HERE / 'poc-start.sh')], timeout=900)
        finally:
            self.env.pop('COMPOSE_PROFILES', None)
        self.installed()

    def start(self):
        require(not any((self.root/n).exists() or (self.root/n).is_symlink() for n in ('capacity.env','policy-capacity')),
                'prepared capacity profile requires dedicated activation lifecycle')
        self.compose(['up', '-d', '--no-build', '--pull', 'never', '--wait', '--wait-timeout', '300'],
                     timeout=360)

    def stop(self):
        self.compose(['stop', '--timeout', '20'], all_profiles=True, timeout=180)

    def health(self):
        states = {}
        for name in BASE + (ORCHESTRATION if self.orchestration else ()):
            result = self.compose(['ps', '-q', name], capture_output=True, text=True, timeout=20)
            cid = result.stdout.strip()
            require(re.fullmatch(r'[a-f0-9]{12,64}', cid), 'missing service: ' + name)
            raw = self.command(['docker', 'inspect', '--type', 'container', '--format',
                '{{json .State}} {{json (index .Config.Labels "com.docker.compose.project")}}', cid],
                capture_output=True, text=True, timeout=20).stdout.strip()
            state_raw, project_raw = raw.rsplit(' ', 1)
            state = json.loads(state_raw)
            require(json.loads(project_raw) == self.project and state.get('Status') == 'running',
                    'service not running: ' + name)
            health = state.get('Health', {}).get('Status')
            require(health == 'healthy' or (name == 'temporal-ui' and health is None),
                    'service not healthy: ' + name)
            states[name] = health or 'RUNNING_NO_HEALTHCHECK'
        return {'result': 'PASS', 'scope': 'SOURCE_SERVICES_ONLY', 'services': states,
                'gamma_qualified': False, 'production_authorized': False}

    def backup(self):
        self.installed()
        directory = self.root / 'backup'
        directory.mkdir(mode=0o700, exist_ok=True)
        private(directory, directory=True)
        fd, tmp = tempfile.mkstemp(prefix='.pg-', suffix='.partial', dir=directory)
        temporary = Path(tmp)
        destination = directory / ('poc-pg-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.dump')
        try:
            with os.fdopen(fd, 'wb') as out:
                self.compose(['exec', '-T', 'postgres', 'pg_dump', '-U', 'aiops', '-Fc', 'aiops'],
                             stdout=out, stderr=subprocess.PIPE, timeout=300)
                out.flush()
                os.fsync(out.fileno())
            require(temporary.stat().st_size > 0, 'empty archive')
            with temporary.open('rb') as inp:
                self.compose(['exec', '-T', 'postgres', 'pg_restore', '--list'],
                             stdin=inp, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60)
            with temporary.open('rb') as inp:
                digest = hashlib.file_digest(inp, 'sha256').hexdigest()
            os.link(temporary, destination)
            return {'result': 'PASS', 'scope': 'POSTGRES_LOGICAL_ONLY', 'archive': str(destination),
                    'sha256': digest, 'bytes': destination.stat().st_size,
                    'restore_tested': False, 'production_authorized': False}
        finally:
            temporary.unlink(missing_ok=True)

    def restore_check(self, archive, sha256):
        """Verify a trusted logical archive in a disconnected disposable DB."""
        from poc_restore_check import verify_restore
        release_lab = str(HERE / 'release-lab')
        if release_lab not in sys.path:
            sys.path.insert(0, release_lab)
        from e17_pg_restore import snapshot
        return verify_restore(self, archive, sha256, snapshot)

    def _capacity_stopped_project(self):
        # Inspect the exact existing project, including stopped containers.
        raw=self.compose(['ps','--all','--quiet'],all_profiles=True,
                         capture_output=True,text=True,timeout=20).stdout.split()
        require(len(raw)==len(BASE+ORCHESTRATION) and len(set(raw))==len(raw),
                'complete stopped orchestration installation required')
        services=set()
        for cid in raw:
            require(re.fullmatch(r'[a-f0-9]{12,64}',cid),'invalid container identity')
            v=json.loads(self.command(['docker','inspect','--type','container','--format',
                '[{{json .State.Status}},{{json (index .Config.Labels "com.docker.compose.project")}},{{json (index .Config.Labels "com.docker.compose.service")}}]',cid],
                capture_output=True,text=True,timeout=20).stdout)
            require(isinstance(v,list) and len(v)==3 and v[0]=='exited' and v[1]==self.project
                    and v[2] in BASE+ORCHESTRATION and v[2] not in services,'foreign or running container')
            services.add(v[2])
        require(services==set(BASE+ORCHESTRATION),'missing stopped service')
        return len(services)

    def capacity_status(self):
        """Read back prepared role identities and validate the graph, never activate."""
        from capacity_profile_contract import ROLES, validate
        require(self.orchestration, 'capacity-status requires --orchestration')
        require(not (self.root/'capacity-activation.pending').exists() and not (self.root/'capacity-activation.pending').is_symlink(),
                'activation already attempted; staging status unavailable')
        self.installed()
        marker=self.root/'capacity.env'
        store=self.root/'policy-capacity'
        private(marker);private(store,directory=True)
        require(not any((self.root/n).exists() or (self.root/n).is_symlink() for n in GUARD_DIRS),
                'guarded collector is incompatible with prepared capacity')
        names=['V3_CAPACITY_'+role+'_TOKEN' for role in ROLES]
        raw=marker.read_text()
        pattern=''.join(key+'=[a-f0-9]{64}\\n' for key in names)
        require(re.fullmatch(pattern,raw),'invalid capacity credential file')
        roles=dict(line.split('=',1) for line in raw.splitlines())
        count=self._capacity_stopped_project()
        require(not any(store.iterdir()),'prepared policy store must remain empty')
        env={k:v for k,v in self.env.items() if not k.startswith('V3_CAPACITY_')}
        env.update(roles)
        cmd=self.base+['-f',str(HERE/'compose.capacity-lab.yml'),'--profile','orchestration','config','--format','json']
        result=self.run(cmd,env=env,cwd=HERE,check=True,capture_output=True,text=True,timeout=30)
        require(len(result.stdout)<=1024*1024,'oversize normalized graph')
        validate(json.loads(result.stdout),self.root)
        return {'result':'PASS','classification':'SOURCE_CAPACITY_PROFILE_PREPARED',
                'services_started':False,'runtime_qualified':False,'actions_submitted':0,
                'production_authorized':False,'roles_prepared':len(roles),'stopped_services':count,
                'credentials_reused':True}

    def _capacity_inventory(self, state):
        ids=self.compose(['ps','--all','--quiet'],all_profiles=True,
                         capture_output=True,text=True,timeout=20).stdout.split()
        require(len(ids)==len(BASE+ORCHESTRATION) and len(set(ids))==len(ids),'unexpected service inventory')
        rows={}
        for cid in ids:
            require(re.fullmatch(r'[a-f0-9]{12,64}',cid),'invalid container id')
            raw=self.command(['docker','inspect','--type','container','--format','{{json .}}',cid],
                capture_output=True,text=True,timeout=20).stdout
            v=json.loads(raw);labels=v['Config']['Labels'];name=labels['com.docker.compose.service']
            require(labels['com.docker.compose.project']==self.project and name in BASE+ORCHESTRATION
                and name not in rows and v['State']['Status']==state,'foreign or unexpected service state')
            require(re.fullmatch(r'sha256:[a-f0-9]{64}',v['Image']) and v['Id'].startswith(cid),'invalid image identity')
            rows[name]=v
        require(set(rows)==set(BASE+ORCHESTRATION),'missing service')
        return rows

    def _capacity_network(self, rows):
        # The idle client profile has no owner, models or foreign containers.
        allowed={v['Id'] for v in rows.values()}
        for name in ('backend','edge'):
            data=json.loads(self.command(['docker','network','inspect',self.project+'_'+name],
                capture_output=True,text=True,timeout=20).stdout)
            require(isinstance(data,list) and len(data)==1,'network identity')
            net=data[0]
            require(net['Name']==self.project+'_'+name and net['Labels']['com.docker.compose.project']==self.project
                    and net['Internal'] is (name=='backend') and set(net.get('Containers') or {})<=allowed,
                    'foreign or unsafe capacity network')

    def _capacity_up(self, cmd, env, phase, services, *, recreate=False):
        require(bool(services) and set(services)<=set(BASE+ORCHESTRATION),'unexpected activation services')
        try:
            self.run(cmd+['up','-d','--no-deps','--no-build','--pull','never',
                          '--force-recreate' if recreate else '--no-recreate',
                          '--wait','--wait-timeout','180',*services],
                     env=env,cwd=HERE,check=True,capture_output=True,text=True,timeout=210)
        except subprocess.CalledProcessError as exc:
            # Classify only; never expose compose output (may include credentials).
            msg=(exc.stderr or '')+' '+(exc.stdout or '')
            suffix=('PORT_COLLISION' if re.search(r'address already in use|port is already allocated',msg,re.I)
                    else 'SERVICE_FAILED')
            raise CapacityActivationError('CAPACITY_'+phase+'_'+suffix) from None
        except subprocess.TimeoutExpired:
            raise CapacityActivationError('CAPACITY_'+phase+'_TIMEOUT') from None

    def _capacity_roles(self, after, roles):
        # Inspect actual configured roles without publishing credentials.
        for name in ('policy','worker'):
            actual=dict(item.split('=',1) for item in after[name]['Config']['Env'])
            expected={k:v for k,v in roles.items() if
                (name=='policy' and not k.endswith('_ACTIVITY_TOKEN')) or
                (name=='worker' and (k.endswith('_ACTIVITY_TOKEN') or k.endswith('_READBACK_TOKEN')))}
            require(actual.get('AIOPS_LAB_AUTONOMY_PROFILE')=='CAPACITY_DISPOSABLE_LAB_V1'
                    and {k:v for k,v in actual.items() if k.startswith('V3_CAPACITY_')}==expected,
                    'activated role configuration mismatch')
        worker=after['worker']
        require(not worker['HostConfig'].get('PortBindings') and
                set(worker['NetworkSettings']['Networks'])=={self.project+'_backend'},'worker exposed')

    def _capacity_identity(self, rows):
        return {name:{'id':row['Id'],'image':row['Image']} for name,row in rows.items()}

    def _capacity_write_once(self, name, value):
        path=self.root/name
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as f:
            json.dump(value,f,sort_keys=True);f.write('\n');f.flush();os.fsync(f.fileno())
        private(path)

    def _capacity_binding(self, rows):
        return {'classification':'SOURCE_CAPACITY_IDLE_BINDING','project':self.project,
            'containers':self._capacity_identity(rows),
            'credential_sha256':hashlib.sha256((self.root/'capacity.env').read_bytes()).hexdigest(),
            'base_env_sha256':hashlib.sha256(self.envfile.read_bytes()).hexdigest(),
            'production_authorized':False,'target_owner_attached':False}

    def capacity_resume(self):
        """First controlled restart of the already verified idle profile."""
        return self._capacity_resume_verified(reopen=False)

    def capacity_reopen(self):
        """Second bounded restart, after a completed first resume and stop."""
        return self._capacity_resume_verified(reopen=True)

    def _capacity_resume_verified(self, *, reopen):
        """Never recreate or resume a partially completed prior attempt."""
        self._resume_stage = 'PREREQUISITES'
        from capacity_profile_contract import ROLES,validate
        require(self.orchestration,'capacity-resume requires --orchestration')
        self.installed()
        for name in ('capacity.env','capacity-activation.pending','capacity-activation.verified.json'):
            private(self.root/name)
        private(self.root/'policy-capacity',directory=True)
        pending,verified=('capacity-reopen.pending','capacity-reopen.verified.json') if reopen else (
                          'capacity-resume.pending','capacity-resume.verified.json')
        require(not any((self.root/n).exists() or (self.root/n).is_symlink() for n in
                        (pending,verified,*GUARD_DIRS)),
                'resume already attempted or incompatible LAB')
        if reopen:
            private(self.root/'capacity-resume.pending')
            private(self.root/'capacity-resume.verified.json')
        self._resume_stage = 'CREDENTIALS'
        raw=(self.root/'capacity.env').read_text()
        names=['V3_CAPACITY_'+role+'_TOKEN' for role in ROLES]
        require(re.fullmatch(''.join(k+'=[a-f0-9]{64}\\n' for k in names),raw),'invalid capacity credential file')
        roles=dict(line.split('=',1) for line in raw.splitlines())
        self._resume_stage = 'STOPPED_INVENTORY'
        before=self._capacity_inventory('exited')
        self._resume_stage = 'STOPPED_NETWORK'
        self._capacity_network(before)
        self._resume_stage = 'BINDING'
        binding=self._capacity_binding(before)
        require(json.loads((self.root/'capacity-activation.verified.json').read_text())==binding,
                'activation identity or credentials changed')
        if reopen:
            require(json.loads((self.root/'capacity-resume.verified.json').read_text())==binding,
                    'first resume identity changed')
        self._resume_stage = 'IMAGES'
        for row in before.values():
            current=self.command(['docker','image','inspect','--format','{{.Id}}',row['Config']['Image']],
                capture_output=True,text=True,timeout=20).stdout.strip()
            require(current==row['Image'],'installed image identity changed')
        self._resume_stage = 'CONFIG'
        env={k:v for k,v in self.env.items() if not k.startswith('V3_CAPACITY_')}
        env.update(roles)
        cmd=self.base+['-f',str(HERE/'compose.capacity-lab.yml'),'--profile','orchestration']
        result=self.run(cmd+['config','--format','json'],env=env,cwd=HERE,check=True,capture_output=True,text=True,timeout=30)
        require(len(result.stdout)<=1024*1024,'oversize normalized graph')
        validate(json.loads(result.stdout),self.root)
        self._resume_stage = 'RESERVATION'
        self._capacity_write_once(pending,{'classification':'SOURCE_CAPACITY_REOPEN_ATTEMPTED' if reopen else 'SOURCE_IDLE_RESUME_ATTEMPTED'})
        self._capacity_up(cmd,env,'RESUME_DATABASES',('postgres','temporal-postgres'))
        self._capacity_up(cmd,env,'RESUME_CORE_TEMPORAL',('core','twin','evidence','temporal'))
        self._capacity_up(cmd,env,'RESUME_CONSOLE',('temporal-ui',))
        self._capacity_up(cmd,env,'RESUME_POLICY_WORKER',('policy','worker'))
        self._resume_stage = 'RUNNING_INVENTORY'
        after=self._capacity_inventory('running')
        self._resume_stage = 'RUNNING_NETWORK'
        self._capacity_network(after)
        self._resume_stage = 'IDENTITY'
        require(self._capacity_binding(after)==binding,'resume identity changed')
        self._resume_stage = 'ROLES'
        self._capacity_roles(after,roles)
        self._resume_stage = 'HEALTH'
        health=self.health()
        require(health['result']=='PASS','resume health failed')
        self._resume_stage = 'RECEIPT'
        self._capacity_write_once(verified,binding)
        return {'result':'PASS','classification':'SOURCE_CAPACITY_REOPENED' if reopen else 'SOURCE_CAPACITY_IDLE_RESUMED',
                'services_healthy':len(health['services']),'containers_preserved':9,
                'existing_images_preserved':True,'credentials_preserved':True,
                'target_owner_attached':False,'actions_submitted':0,
                'runtime_qualified':False,'production_authorized':False}

    def capacity_start(self):
        """One first activation of a prepared idle LAB, without a target owner."""
        from capacity_profile_contract import ROLES,validate
        marker=self.root/'capacity-activation.pending'
        require(not marker.exists() and not marker.is_symlink(),'activation already attempted; inspect and stop')
        self.capacity_status()
        before=self._capacity_inventory('exited')
        self._capacity_network(before)
        # Ensure tags still resolve to exactly the installed local images.
        for row in before.values():
            current=self.command(['docker','image','inspect','--format','{{.Id}}',row['Config']['Image']],
                capture_output=True,text=True,timeout=20).stdout.strip()
            require(current==row['Image'],'installed image identity changed')
        roles=dict(line.split('=',1) for line in (self.root/'capacity.env').read_text().splitlines())
        env={k:v for k,v in self.env.items() if not k.startswith('V3_CAPACITY_')}
        env.update(roles)
        cmd=self.base+['-f',str(HERE/'compose.capacity-lab.yml'),'--profile','orchestration']
        result=self.run(cmd+['config','--format','json'],env=env,cwd=HERE,check=True,capture_output=True,text=True,timeout=30)
        require(len(result.stdout)<=1024*1024,'oversize normalized graph')
        validate(json.loads(result.stdout),self.root)
        # Once mutation is attempted never retry automatically. A failed
        # activation keeps the marker and requires operator inspection/stop.
        fd=os.open(marker,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as f:
            f.write('SOURCE_IDLE_ACTIVATION_ATTEMPTED\n');f.flush();os.fsync(f.fileno())
        self._capacity_up(cmd,env,'DATABASES',('postgres','temporal-postgres'))
        self._capacity_up(cmd,env,'CORE_TEMPORAL',('core','twin','evidence','temporal'))
        self._capacity_up(cmd,env,'CONSOLE',('temporal-ui',))
        self._capacity_up(cmd,env,'POLICY_WORKER',('policy','worker'),recreate=True)
        try:
            after=self._capacity_inventory('running')
        except (ValueError,KeyError,TypeError,subprocess.SubprocessError):
            raise CapacityActivationError('CAPACITY_POST_INVENTORY') from None
        try:self._capacity_network(after)
        except (ValueError,KeyError,TypeError,subprocess.SubprocessError):
            raise CapacityActivationError('CAPACITY_POST_NETWORK') from None
        for name,row in after.items():
            if row['Image']!=before[name]['Image']:raise CapacityActivationError('CAPACITY_IMAGE_CHANGED')
            if name not in ('policy','worker') and row['Id']!=before[name]['Id']:raise CapacityActivationError('CAPACITY_UNRELATED_RECREATED')
        self._capacity_roles(after,roles)
        try:
            health=self.health()
            require(health['result']=='PASS','service health failed')
        except (ValueError,KeyError,TypeError,subprocess.SubprocessError):
            raise CapacityActivationError('CAPACITY_POST_HEALTH') from None
        self._capacity_write_once('capacity-activation.verified.json',self._capacity_binding(after))
        return {'result':'PASS','classification':'SOURCE_CAPACITY_IDLE_ACTIVATED','services_started':True,
            'services_healthy':len(health['services']),'existing_images_preserved':True,
            'unrelated_containers_preserved':7,'target_owner_attached':False,'actions_submitted':0,
            'runtime_qualified':False,'production_authorized':False}

    def capacity_prepare(self):
        """Prepare a private capability profile on an explicitly stopped source LAB.

        No services start, no action is submitted. The persistent file is a
        staging boundary, not an activation receipt. Never overwrite it.
        """
        from capacity_profile_contract import ROLES, validate
        require(self.orchestration, 'capacity-prepare requires --orchestration')
        self.installed()
        require(not any((self.root/n).exists() or (self.root/n).is_symlink() for n in
                        ('capacity.env','policy-capacity',*GUARD_DIRS)),
                'capacity preparation requires a clean unguarded LAB profile')
        self._capacity_stopped_project()
        # Use the actual persistent role identities in the normalized graph.
        roles={'V3_CAPACITY_'+role+'_TOKEN':secrets.token_hex(32) for role in ROLES}
        env={k:v for k,v in self.env.items() if not k.startswith('V3_CAPACITY_')}
        env.update(roles)
        cmd=self.base+['-f',str(HERE/'compose.capacity-lab.yml'),'--profile','orchestration','config','--format','json']
        result=self.run(cmd,env=env,cwd=HERE,check=True,capture_output=True,text=True,timeout=30)
        require(len(result.stdout)<=1024*1024,'oversize normalized graph')
        validate(json.loads(result.stdout),self.root)
        # Exclusive file creation and private permissions. A partial
        # preparation requires investigation; do not retry/overwrite.
        marker=self.root/'capacity.env'
        fd=os.open(marker,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as f:
            for key,token in roles.items():f.write(key+'='+token+'\n')
            f.flush();os.fsync(f.fileno())
        store=self.root/'policy-capacity'
        store.mkdir(mode=0o700)
        private(marker);private(store,directory=True)
        return {'result':'PASS','classification':'SOURCE_CAPACITY_PROFILE_PREPARED',
                'services_started':False,'runtime_qualified':False,'actions_submitted':0,
                'production_authorized':False,'roles_prepared':len(roles)}

    def capacity_check(self):
        """Read-only prevalidation of the shared capacity overlay.

        Generate transient isolated credentials for normalization only. Never
        activate Policy, provision a store, change the existing installation,
        or persist these sample credentials.
        """
        from capacity_profile_contract import ROLES, validate
        require(self.orchestration, 'capacity-check requires --orchestration')
        self.installed()
        candidate = self.root / 'policy-capacity'
        if candidate.exists() or candidate.is_symlink():
            private(candidate, directory=True)
        env = {k:v for k,v in self.env.items() if not k.startswith('V3_CAPACITY_')}
        env.update({'V3_CAPACITY_'+role+'_TOKEN': secrets.token_hex(32) for role in ROLES})
        cmd = self.base + ['-f', str(HERE / 'compose.capacity-lab.yml'),
                           '--profile', 'orchestration', 'config', '--format', 'json']
        # Never pass this graph or captured stderr to the caller: it contains
        # the existing installation credentials and transient role tokens.
        result = self.run(cmd, env=env, cwd=HERE, check=True, capture_output=True,
                          text=True, timeout=30)
        require(len(result.stdout) <= 1024*1024, 'oversize normalized graph')
        graph = json.loads(result.stdout)
        report = validate(graph, self.root)
        return {**report, 'project': self.project, 'scope': 'SOURCE_PREFLIGHT_ONLY',
                'credentials_persisted': False, 'services_started': False,
                'actions_submitted': 0}

    def capacity_models_start(self):
        from capacity_client_models import start_models
        return start_models(self)

    def capacity_models_status(self):
        from capacity_client_models import status_models
        return status_models(self)

    def capacity_demo(self):
        from capacity_client_demo import run_demo
        return run_demo(self)

    def capacity_gamma(self):
        require(self.orchestration,'capacity-gamma requires --orchestration')
        self.installed()
        self.command([sys.executable,str(HERE/'poc-gamma.py'),'--capacity-advisory'])

    def gamma(self, provision=False, port=None):
        self.installed()
        require(not any((self.root/n).exists() or (self.root/n).is_symlink() for n in ('capacity.env','policy-capacity')),
                'prepared capacity profile requires dedicated activation lifecycle')
        args = [sys.executable, str(HERE / 'poc-gamma.py')]
        if provision:
            args.append('--provision-collector')
        elif any((self.root / n).exists() or (self.root / n).is_symlink() for n in GUARD_DIRS):
            require(type(port) is int and 1024 <= port <= 65535 and port not in (7770, 7777, 7790),
                    'explicit guarded GAMMA port required')
            self.env['V3_GUARDED_GAMMA_PORT'] = str(port)
            args.append('--guarded-collector')
        self.command(args)


def resume_for_cli(ctl, *, reopen):
    """Emit only a fixed phase and exception category. Never emit captured streams."""
    ctl._resume_stage = 'PREREQUISITES'
    try:
        return ctl.capacity_reopen() if reopen else ctl.capacity_resume()
    except CapacityActivationError:
        raise
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        phase = ctl._resume_stage
        if phase not in ["PREREQUISITES","CREDENTIALS","STOPPED_INVENTORY","STOPPED_NETWORK","BINDING","IMAGES","CONFIG","RESERVATION","RUNNING_INVENTORY","RUNNING_NETWORK","IDENTITY","ROLES","HEALTH","RECEIPT"]:
            phase = 'UNKNOWN'
        kind = ('TIMEOUT' if isinstance(exc, subprocess.TimeoutExpired) else
                'PROCESS' if isinstance(exc, subprocess.SubprocessError) else
                'IO' if isinstance(exc, OSError) else 'CONTRACT')
        prefix = 'CAPACITY_REOPEN_' if reopen else 'CAPACITY_RESUME_'
        raise CapacityActivationError(prefix + phase + '_' + kind) from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('install', 'start', 'stop', 'health', 'backup', 'restore-check', 'provision', 'gamma', 'capacity-check', 'capacity-prepare', 'capacity-status', 'capacity-start', 'capacity-resume', 'capacity-reopen', 'capacity-models-start', 'capacity-models-status', 'capacity-demo', 'capacity-gamma'))
    parser.add_argument('--root', default=os.environ.get('V3_ROOT', '/srv/aiops-v3'))
    parser.add_argument('--orchestration', action='store_true')
    parser.add_argument('--port', type=int)
    parser.add_argument('--archive', help='trusted backup basename under V3_ROOT/backup')
    parser.add_argument('--sha256', help='expected digest from the backup receipt')
    args = parser.parse_args(argv)
    if args.action in ('capacity-check','capacity-prepare','capacity-status','capacity-start','capacity-resume','capacity-reopen','capacity-models-start','capacity-models-status','capacity-demo','capacity-gamma') and (not args.orchestration or args.port is not None):
        parser.error('capacity commands require --orchestration and no --port')
    if args.action == 'restore-check':
        if (not args.archive or not re.fullmatch(r'poc-pg-[0-9]{8}T[0-9]{12}Z\.dump', args.archive)
                or not args.sha256 or not re.fullmatch(r'[a-f0-9]{64}', args.sha256)):
            parser.error('restore-check requires canonical --archive and --sha256')
        if args.port is not None:
            parser.error('--port is not valid for restore-check')
    elif args.archive is not None or args.sha256 is not None:
        parser.error('--archive and --sha256 are only valid for restore-check')
    try:
        ctl = Lifecycle(args.root, args.orchestration)
        if args.action in ('provision', 'gamma'):
            ctl.gamma(provision=args.action == 'provision', port=args.port)
        else:
            if args.action == 'restore-check':
                report = ctl.restore_check(args.archive, args.sha256)
            elif args.action == 'capacity-check':
                report = ctl.capacity_check()
            elif args.action == 'capacity-prepare':
                report = ctl.capacity_prepare()
            elif args.action == 'capacity-status':
                report = ctl.capacity_status()
            elif args.action == 'capacity-start':
                report = ctl.capacity_start()
            elif args.action == 'capacity-resume':
                report = resume_for_cli(ctl, reopen=False)
            elif args.action == 'capacity-reopen':
                report = resume_for_cli(ctl, reopen=True)
            elif args.action == 'capacity-models-start':
                report = ctl.capacity_models_start()
            elif args.action == 'capacity-models-status':
                report = ctl.capacity_models_status()
            elif args.action == 'capacity-demo':
                report = ctl.capacity_demo()
            elif args.action == 'capacity-gamma':
                report = ctl.capacity_gamma()
            else:
                report = getattr(ctl, args.action)()
            if report is not None:
                print(json.dumps(report, sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        # Never emit subprocess captured output or credentials.
        print('POC command failed: ' + (str(exc) if isinstance(exc,CapacityActivationError) else type(exc).__name__), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    # CLI helpers import pocctl; share the same exception class and lifecycle.
    sys.modules['pocctl'] = sys.modules[__name__]
    raise SystemExit(main())
