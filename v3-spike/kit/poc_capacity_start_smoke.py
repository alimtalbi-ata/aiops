"""Real idle activation proof; no target or model owner is launched."""
import json,os,subprocess,sys
from pathlib import Path
from pocctl import Lifecycle
from poc_capacity_prepare_smoke import cli,inventory,check

def main():
    ctl=Lifecycle(os.environ['V3_ROOT'],True);ctl.installed()
    before=inventory(ctl)
    creds=(ctl.root/'capacity.env').read_bytes()
    receipt=cli(ctl,'capacity-start')
    check(receipt['result']=='PASS' and receipt['services_healthy']==9
          and receipt['unrelated_containers_preserved']==7 and receipt['target_owner_attached'] is False
          and receipt['actions_submitted']==0 and receipt['runtime_qualified'] is False
          and receipt['production_authorized'] is False,'ACTIVATION_RECEIPT')
    cli(ctl,'capacity-start',2);cli(ctl,'start',2)
    ctl.stop()
    after=inventory(ctl)
    check(all(before[name]==after[name] for name in before if name not in ('policy','worker')),'UNRELATED_SERVICE_CHANGED')
    check((ctl.root/'capacity.env').read_bytes()==creds,'CREDENTIAL_MUTATION')
    check((ctl.root/'capacity-activation.pending').is_file(),'MISSING_ACTIVATION_MARKER')
    resumed=cli(ctl,'capacity-resume')
    check(resumed['result']=='PASS' and resumed['containers_preserved']==9 and
          resumed['services_healthy']==9 and resumed['actions_submitted']==0 and
          resumed['target_owner_attached'] is False and resumed['runtime_qualified'] is False,'RESUME_RECEIPT')
    cli(ctl,'capacity-resume',2)
    advisory=None
    if '--gamma-proof' in sys.argv[1:]:
        from poc_capacity_gamma_smoke import qualify
        advisory=qualify(ctl)
    autonomy=None
    if '--autonomy-proof' in sys.argv[1:]:
        check(advisory is not None,'ADVISORY_REQUIRED')
        from poc_capacity_autonomy_smoke import qualify_autonomy
        autonomy=qualify_autonomy(ctl,advisory)
    ctl.stop()
    check(after==inventory(ctl),'RESUME_CONTAINER_CHANGED')
    check((ctl.root/'capacity.env').read_bytes()==creds,'RESUME_CREDENTIAL_MUTATION')
    return {**receipt,'source_sha':os.environ['GITHUB_SHA'],'stopped_after_activation':len(after),
            'activation_replay_refused':True,'credentials_preserved':True,'resume':resumed,
            'resume_replay_refused':True,'stopped_after_resume':len(after),'gamma_advisory':advisory,'autonomy':autonomy}

if __name__=='__main__':
    try:print(json.dumps(main(),sort_keys=True))
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        import re
        code=str(exc) if isinstance(exc,ValueError) and re.fullmatch(r'[A-Z0-9_]{1,90}',str(exc)) else type(exc).__name__
        print('Idle activation proof failed: '+code,file=sys.stderr);raise SystemExit(2)
