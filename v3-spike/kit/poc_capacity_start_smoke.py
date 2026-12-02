"""Real idle activation proof; no target or model owner is launched."""
import json,os,subprocess,sys
from pathlib import Path
from pocctl import Lifecycle
from poc_capacity_prepare_smoke import cli,inventory,check

def preserve_pre_action(path,source,activation,resume,advisory):
    """Exclusive redacted checkpoint: never claim completion of autonomy."""
    import re
    check(re.fullmatch(r'[a-f0-9]{40}',source) is not None,'CHECKPOINT_SOURCE')
    check(activation['result']==resume['result']=='PASS'
          and activation['services_healthy']==resume['services_healthy']==9
          and activation['actions_submitted']==resume['actions_submitted']==0
          and resume['containers_preserved']==9,'CHECKPOINT_RUNTIME')
    check(advisory['source_sha']==source and advisory['result']=='PASS'
          and advisory['action_attempts']==advisory['worker_submissions']==0
          and advisory['launcher_reopen_verified'] is True,'CHECKPOINT_ADVISORY')
    record={'classification':'CI_CLIENT_PRE_ACTION_CHECKPOINT','source_sha':source,
            'result':'PASS_PRE_ACTION_ONLY','services_healthy':9,'containers_preserved':9,
            'review_id':advisory['review_id'],'review_sha256':advisory['review_sha256'],
            'decision_sha256':advisory['decision_sha256'],'run_ids':advisory['run_ids'],
            'evidence_count':advisory['evidence_count'],'actions_submitted':0,
            'autonomy_qualified':False,'production_authorized':False}
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as stream:
        json.dump(record,stream,sort_keys=True);stream.write('\n');stream.flush();os.fsync(stream.fileno())
    return record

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
        # Separate proof survives a later failing demo without being mistaken
        # for the complete capacity-start-proof.
        check(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted',
              'CHECKPOINT_CI_SCOPE')
        temp=Path(os.environ['RUNNER_TEMP'])
        check(temp.is_absolute() and temp.resolve()==temp and temp.is_dir(),'CHECKPOINT_DIR')
        preserve_pre_action(temp/'capacity-client-pre-action.json',os.environ['GITHUB_SHA'],receipt,resumed,advisory)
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
