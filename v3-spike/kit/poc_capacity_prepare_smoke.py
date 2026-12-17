"""Qualification of staged client profile against actual stopped orchestration."""
import json,os,subprocess,sys
from pathlib import Path
from pocctl import Lifecycle,BASE,ORCHESTRATION,private
from capacity_profile_contract import ROLES

def check(ok,code):
    if not ok:raise ValueError(code)

def inventory(ctl):
    ids=ctl.compose(['ps','--all','--quiet'],all_profiles=True,capture_output=True,text=True,timeout=20).stdout.split()
    rows={}
    for cid in ids:
        v=json.loads(ctl.command(['docker','inspect','--type','container','--format',
            '[{{json .Id}},{{json .RestartCount}},{{json .State.Status}},{{json (index .Config.Labels "com.docker.compose.project")}},{{json (index .Config.Labels "com.docker.compose.service")}}]',cid],
            capture_output=True,text=True,timeout=20).stdout)
        ident,count,state,project,service=v
        check(project==ctl.project and state=='exited' and service not in rows,'CONTAINER_STATE')
        rows[service]=(ident,count)
    check(set(rows)==set(BASE+ORCHESTRATION),'SERVICE_SET')
    return rows

def cli(ctl,action,expected=0):
    proc=subprocess.run([sys.executable,str(Path(__file__).with_name('pocctl.py')),action,'--orchestration'],
        cwd=Path(__file__).parent,env=ctl.env,capture_output=True,text=True,
        timeout=920 if action in ('capacity-start','capacity-resume') else 60)
    if proc.returncode!=expected:
        if action=="capacity-resume" and expected==2 and proc.returncode==0:
            raise ValueError("CAPACITY_RESUME_REPLAY_ACCEPTED")
        import re
        match=re.fullmatch(r'POC command failed: (CAPACITY_[A-Z0-9_]{1,80})\s*',proc.stderr)
        raise ValueError(match.group(1) if match else 'CLI_'+action.upper().replace('-','_'))
    if expected:
        check(not proc.stdout.strip(),'UNEXPECTED_OUTPUT')
        return
    return json.loads(proc.stdout)

def main():
    ctl=Lifecycle(os.environ['V3_ROOT'],True);ctl.installed()
    before=inventory(ctl);original=ctl.envfile.read_bytes()
    marker=ctl.root/'capacity.env';store=ctl.root/'policy-capacity'
    check(not marker.exists() and not store.exists(),'EXISTING_PROFILE')
    prepared=cli(ctl,'capacity-prepare')
    private(marker);private(store,directory=True)
    roles=dict(line.split('=',1) for line in marker.read_text().splitlines())
    check(set(roles)=={'V3_CAPACITY_'+r+'_TOKEN' for r in ROLES} and len(set(roles.values()))==5,'ROLE_SET')
    saved=marker.read_bytes();stat=marker.stat()
    status=cli(ctl,'capacity-status')
    cli(ctl,'capacity-prepare',2);cli(ctl,'start',2);cli(ctl,'provision',2)
    check(prepared['result']==status['result']=='PASS' and status['credentials_reused'] is True,'PREPARE_STATUS')
    check(all(v['services_started'] is False and v['runtime_qualified'] is False and v['actions_submitted']==0 and v['production_authorized'] is False for v in (prepared,status)),'UNSAFE_REPORT')
    check(saved==marker.read_bytes() and stat.st_ino==marker.stat().st_ino and stat.st_mtime_ns==marker.stat().st_mtime_ns,'CREDENTIAL_MUTATION')
    check(original==ctl.envfile.read_bytes() and not any(store.iterdir()) and before==inventory(ctl),'STATE_MUTATION')
    check(not any(token in json.dumps([prepared,status]) for token in roles.values()),'CREDENTIAL_LEAK')
    return {'classification':'SOURCE_CAPACITY_PREPARATION_PROOF','source_sha':os.environ['GITHUB_SHA'],
        'result':'PASS','stopped_containers_preserved':len(before),'roles_prepared':len(roles),'role_reuse_verified':True,
        'replay_refused':True,'ordinary_start_refused':True,'collector_provision_refused':True,
        'policy_store_empty':True,'runtime_qualified':False,'production_authorized':False,'actions_submitted':0}

if __name__=='__main__':
    try:print(json.dumps(main(),sort_keys=True))
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        # Fixed codes only, not captured output or environment.
        code=str(exc) if isinstance(exc,ValueError) and str(exc).replace('_','').isalnum() and str(exc).isupper() else type(exc).__name__
        print('Capacity preparation proof failed: '+code,file=sys.stderr);raise SystemExit(2)
