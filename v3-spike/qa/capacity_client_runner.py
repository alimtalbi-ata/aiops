"""Dedicated client LAB container entrypoint. The CI runner is unchanged."""
import json,os,re,stat,sys
from functools import partial
from pathlib import Path

def binding(env,marker,source,mode):
    oci = marker.get('classification') == 'OCI_CLIENT_DEMO_ATTEMPTED'
    expected = {'classification','source_sha','worker_image_id','runner_image_id','project'}
    if oci: expected.add('bom_sha256')
    if (not __debug__ or mode not in ('publish','readback')
            or any(k in env for k in ('GITHUB_ACTIONS','RUNNER_ENVIRONMENT','GITHUB_SHA'))
            or env.get('V3_ROOT')!='/lab-state'
            or not re.fullmatch(r'[a-f0-9]{40}',source)
            or env.get('V3_CLIENT_SOURCE_SHA')!=source
            or set(marker)!=expected
            or marker['classification'] not in ('SOURCE_CLIENT_DEMO_ATTEMPTED','OCI_CLIENT_DEMO_ATTEMPTED')
            or (oci and (marker['project']!='v3-capacity-oci-idle-ci' or not re.fullmatch(r'sha256:[a-f0-9]{64}',marker['bom_sha256'])
                or env.get('V3_CLIENT_BOM_SHA256')!=marker['bom_sha256']))
            or (not oci and ('V3_CLIENT_BOM_SHA256' in env or not re.fullmatch(r'aiops-v3-poc-[a-f0-9]{12}',marker['project'])))
            or marker['source_sha']!=source
            or not all(re.fullmatch(r'sha256:[a-f0-9]{64}',marker[k]) for k in ('worker_image_id','runner_image_id'))
            or not re.fullmatch(r'[a-f0-9]{64}',env.get('V3_LAB_TOKEN',''))
            or env.get('AIOPS_INTERNAL_TOKEN')!=env.get('V3_LAB_TOKEN')
            or env.get('AIOPS_LAB_AUTONOMY_PROFILE')!='CAPACITY_DISPOSABLE_LAB_V1'):
        raise ValueError('invalid client LAB binding')
    return Path('/lab-state')

def campaign_options(mode,oci,batch,env):
    # Both deployment entrypoints have already verified their source/BOM binding.
    # Readback must never acquire a submission callback.
    return {"batch_action":partial(batch,env=env)} if mode=="publish" else {}

def _main(phase):
    if len(sys.argv)!=2 or not Path('/.dockerenv').is_file():raise ValueError('dedicated LAB container required')
    mode=sys.argv[1]
    oci='V3_CLIENT_BOM_SHA256' in os.environ
    path=Path('/lab-state/client-binding.json' if oci else '/client-binding.json');info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_mode&0o077 or info.st_nlink!=1:raise ValueError('invalid binding file')
    source=Path('/lab/source-sha').read_text().strip()
    root=binding(os.environ,json.loads(path.read_text()),source,mode)
    if oci and (os.getuid()!=1000 or info.st_uid!=1000 or path.resolve()!=path):raise ValueError('invalid OCI binding ownership')
    proof=Path('/lab-state/capacity-oci-report.json' if oci else '/proof/capacity-real-ai.json')
    phase[0]='STORES'
    for name in ('capacity-real-ai','enterprise-e2'):
        sub=root/name
        if not sub.is_dir() or sub.resolve()!=sub:raise ValueError('missing bounded store')
    phase[0]='IMPORTS'
    from capacity_product_transport import deployment_roles,readback_token,run_action,run_actions,policy_readback,prove_policy_denial,ROLES
    from capacity_temporal_ci import relays,PORTS
    from multidomain_capacity_action_verify import _campaign
    phase[0]='ROLES'
    if mode=='publish':
        deployment_roles(os.environ)
        PORTS.update({18114:('v3-capacity-ai-a',11434,{'GET':r'/api/(?:tags|version)','POST':r'/v1/chat/completions'}),
                      18115:('v3-capacity-ai-c',11434,{'GET':r'/api/(?:tags|version)','POST':r'/v1/chat/completions'})})
        if proof.exists() or proof.is_symlink():raise ValueError('unexpected prior proof')
        report_path=None
    else:
        if {k for k in ROLES if k in os.environ}!={'V3_CAPACITY_READBACK_TOKEN'}:raise ValueError('readback role scope')
        readback_token(os.environ)
        report_path=str(proof)
    transport=tuple(partial(fn,env=os.environ) for fn in (run_action,policy_readback,prove_policy_denial))
    phase[0]='RELAYS'
    with relays():
        phase[0]='CAMPAIGN'
        result=_campaign(mode,report_path,clock_root=root,source_sha=source,token=os.environ['V3_LAB_TOKEN'],
                         orchestrated=True,real_ai=True,transport=transport,**campaign_options(mode,oci,run_actions,os.environ))
    print(json.dumps(result,sort_keys=True))

def main():
    phase=['BINDING']
    try:
        _main(phase)
    except Exception:
        print('CAPACITY_RUNNER_'+phase[0],file=sys.stderr)
        raise SystemExit(2) from None

if __name__=='__main__':main()
