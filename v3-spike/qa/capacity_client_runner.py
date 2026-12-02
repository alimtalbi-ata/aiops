"""Dedicated client LAB container entrypoint. The CI runner is unchanged."""
import json,os,re,stat,sys
from functools import partial
from pathlib import Path

def binding(env,marker,source,mode):
    if (not __debug__ or mode not in ('publish','readback')
            or any(k in env for k in ('GITHUB_ACTIONS','RUNNER_ENVIRONMENT','GITHUB_SHA'))
            or env.get('V3_ROOT')!='/lab-state'
            or not re.fullmatch(r'[a-f0-9]{40}',source)
            or env.get('V3_CLIENT_SOURCE_SHA')!=source
            or set(marker)!={'classification','source_sha','worker_image_id','runner_image_id','project'}
            or marker['classification']!='SOURCE_CLIENT_DEMO_ATTEMPTED'
            or marker['source_sha']!=source
            or not re.fullmatch(r'aiops-v3-poc-[a-f0-9]{12}',marker['project'])
            or not all(re.fullmatch(r'sha256:[a-f0-9]{64}',marker[k]) for k in ('worker_image_id','runner_image_id'))
            or not re.fullmatch(r'[a-f0-9]{64}',env.get('V3_LAB_TOKEN',''))
            or env.get('AIOPS_INTERNAL_TOKEN')!=env.get('V3_LAB_TOKEN')
            or env.get('AIOPS_LAB_AUTONOMY_PROFILE')!='CAPACITY_DISPOSABLE_LAB_V1'):
        raise ValueError('invalid client LAB binding')
    return Path('/lab-state')

def _main(phase):
    if len(sys.argv)!=2 or not Path('/.dockerenv').is_file():raise ValueError('dedicated LAB container required')
    mode=sys.argv[1]
    path=Path('/client-binding.json');info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_mode&0o077 or info.st_nlink!=1:raise ValueError('invalid binding file')
    source=Path('/lab/source-sha').read_text().strip()
    root=binding(os.environ,json.loads(path.read_text()),source,mode)
    phase[0]='STORES'
    for name in ('capacity-real-ai','enterprise-e2'):
        sub=root/name
        if not sub.is_dir() or sub.resolve()!=sub:raise ValueError('missing bounded store')
    phase[0]='IMPORTS'
    from capacity_product_transport import deployment_roles,readback_token,run_action,policy_readback,prove_policy_denial,ROLES
    from capacity_temporal_ci import relays,PORTS
    from multidomain_capacity_action_verify import _campaign
    phase[0]='ROLES'
    if mode=='publish':
        deployment_roles(os.environ)
        PORTS.update({18114:('v3-capacity-ai-a',11434,{'GET':r'/api/(?:tags|version)','POST':r'/v1/chat/completions'}),
                      18115:('v3-capacity-ai-c',11434,{'GET':r'/api/(?:tags|version)','POST':r'/v1/chat/completions'})})
        if Path('/proof/capacity-real-ai.json').exists():raise ValueError('unexpected prior proof')
        report_path=None
    else:
        if {k for k in ROLES if k in os.environ}!={'V3_CAPACITY_READBACK_TOKEN'}:raise ValueError('readback role scope')
        readback_token(os.environ)
        report_path='/proof/capacity-real-ai.json'
    transport=tuple(partial(fn,env=os.environ) for fn in (run_action,policy_readback,prove_policy_denial))
    phase[0]='RELAYS'
    with relays():
        phase[0]='CAMPAIGN'
        result=_campaign(mode,report_path,clock_root=root,source_sha=source,token=os.environ['V3_LAB_TOKEN'],
                         orchestrated=True,real_ai=True,transport=transport)
    print(json.dumps(result,sort_keys=True))

def main():
    phase=['BINDING']
    try:
        _main(phase)
    except Exception:
        print('CAPACITY_RUNNER_'+phase[0],file=sys.stderr)
        raise SystemExit(2) from None

if __name__=='__main__':main()
