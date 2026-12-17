"""CI-only qualification of autonomy on the *same* installed client LAB.

Reuse the existing guarded campaign runner; no production launcher or arbitrary
target, no host/shell command supplied by an incident or a model.
"""
import json,os,subprocess,sys
from pathlib import Path
from contextlib import contextmanager
from urllib.error import HTTPError
from pocctl import require,private
from capacity_client_advisory import running_profile
from poc_capacity_gamma_smoke import gamma
from model_attestation import IMAGE
from enterprise_context import digest
from enterprise_clock import EnterpriseClock

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
FAMILIES={'CPU_SATURATION','DISK_CAPACITY','DB_CONNECTION_SATURATION'}

@contextmanager
def _http_stage(stage):
    try:
        yield
    except HTTPError as exc:
        # The CI entrypoint only prints bounded ValueError codes. Do not copy
        # exc.url, the query, headers, response body or the exception text.
        code=exc.code
        status=str(code) if type(code) is int and 100<=code<=599 else 'UNKNOWN'
        raise ValueError(f'CAPACITY_HTTP_{stage}_{status}') from None


def _readback_call(call,path,payload=None):
    route=path.partition('?')[0]
    stage={
        '/api/v1/ai-decision':'AI_DECISION',
        '/api/v1/resolution-memory':'RESOLUTION_MEMORY',
    }.get(route,'OTHER_READBACK')
    with _http_stage(stage):
        return call(path,payload)


def _client_demo_error(stderr):
    """Report one known CLI phase, never the captured Compose output."""
    prefix = 'POC command failed: '
    lines = stderr.removesuffix('\n').split('\n')
    markers = [line for line in lines if line.startswith(prefix)]
    if not markers or len(markers) != 1 or markers[0] != lines[-1]:
        return 'CLIENT_DEMO_FAILED'
    phase = lines[-1].removeprefix(prefix + 'CAPACITY_DEMO_')
    fixed = {
        'PRECHECK', 'SOURCE', 'STATE', 'LEDGER', 'PROFILE', 'MODELS', 'INVENTORY',
        'BUILD_BASE', 'BUILD_ARCHIVE', 'BUILD_IMAGE', 'BUILD_VERIFY', 'BINDING',
        'ATTACH', 'PUBLISH', 'DETACH', 'VERIFY', 'RESTART', 'READBACK', 'FINAL',
    }
    runner = {
        'CREATE', 'INSPECT', 'EXECUTE', 'RESULT',
        'BINDING', 'STORES', 'IMPORTS', 'ROLES', 'RELAYS', 'CAMPAIGN',
    }
    stage, _, detail = phase.partition('_')
    if phase in fixed or (stage in {'PUBLISH', 'READBACK'} and detail in runner):
        return 'CAPACITY_DEMO_' + phase
    return 'CLIENT_DEMO_FAILED'


def qualify_autonomy(ctl,advisory):
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
        and str(ctl.root)=='/tmp/aiops-v3-ci','CI scope')
    sha=os.environ['GITHUB_SHA']
    before=ctl._capacity_binding(ctl._capacity_inventory('running'))
    # Execute the actual client command with no GitHub runtime flags.
    env={k:v for k,v in ctl.env.items() if k not in ('GITHUB_ACTIONS','RUNNER_ENVIRONMENT','GITHUB_SHA')}
    proc=subprocess.run([sys.executable,str(HERE/'pocctl.py'),'capacity-demo','--orchestration'],
        cwd=HERE,env=env,capture_output=True,text=True,timeout=2000)
    if proc.returncode!=0:
        # Allow only fixed phase codes, never captured subprocess output.
        raise ValueError(_client_demo_error(proc.stderr))
    demo=json.loads(proc.stdout)
    require(demo['result']=='PASS' and demo['source_sha']==sha and demo['ci_execution_flags_used'] is False
            and demo['prior_reviews_preserved']==1,'client demo receipt')
    worker=demo['worker_image_id'];image_id=demo['runner_image_id'];reopened=demo['post_action_stack_restart']
    proof_root=ctl.root/'capacity-client-proof'
    report=json.loads((proof_root/'capacity-real-ai.json').read_text())
    from capacity_client_demo import verify_concurrent_report
    reread=json.loads((proof_root/'capacity-real-ai-readback.json').read_text())
    concurrency=verify_concurrent_report(report,reread)
    require(demo['concurrency']==concurrency,'client concurrency receipt mismatch')
    require(report['prior_reviews']=={advisory['review_id']:{
        'receipt_sha256':advisory['review_sha256'],'decision_sha256':advisory['decision_sha256']}},'prior review mismatch')
    def write_private(path,data):
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as stream:
            json.dump(data,stream,sort_keys=True);stream.write('\n');stream.flush();os.fsync(stream.fileno())
        private(path)
    # Reopen the real client launcher after the owner has been removed.
    visible=[]
    with _http_stage('REOPEN_RUNTIME'), gamma(ctl,with_origin=True) as (call,origin):
        def readback(path,payload=None):
            return _readback_call(call,path,payload)
        for case in report['cases']+report['negative_cases']:
            review=case['review']
            decision=readback('/api/v1/ai-decision',{'review_id':review['review_id'],'run_ids':review['run_ids']})
            require(decision['decision_sha256']==review['handoff']['decision_sha256']
                    and decision['inference_performed'] is False,'GAMMA decision mismatch')
            ids=[case['original_run_id']]
            if case['status']=='RECOVERED':ids.append(case['comparison_run_id'])
            ids.append(case['fresh_observation']['run_id'])
            for rid in ids:
                expected=[{'case':case['learn']['record'],'case_sha256':case['learn']['case_sha256']}] if (
                    case['status']=='RECOVERED' and rid!=case['fresh_observation']['run_id']) else []
                observed=readback('/api/v1/resolution-memory?run_id='+rid)
                require(observed['cases']==expected,'GAMMA Learn mismatch')
                visible.append({'run_id':rid,'learned':bool(expected)})
        # The exact same desktop test used by the component campaign now
        # exercises the real installed client launcher, not a second server.
        sys.path.insert(0,str(HERE.parent/'qa'))
        from capacity_learn_browser import readback_views
        clock=EnterpriseClock(str(ctl.root))
        with _http_stage('BROWSER_READBACK'):
            browser=readback_views(report,clock,readback,origin,proof_root/'browser')
        require(browser['result']=='PASS' and browser['source_sha']==sha
                and browser['positive_views']==6 and browser['negative_views']==9
                and len(browser['recurrence_views'])==3
                and browser['inference_performed'] is False
                and {v['run_id']:v['learned_reference_present'] for v in browser['views']}
                    =={v['run_id']:v['learned'] for v in visible},'client browser proof mismatch')
        write_private(proof_root/'capacity-client-browser.json',browser)
    rows_after=ctl._capacity_inventory('running')
    ctl._capacity_network(rows_after)
    require(ctl._capacity_binding(rows_after)==before,'installed runtime identity changed')
    return {'classification':'CI_INSTALLED_CLIENT_CAPACITY_AUTONOMY','source_sha':sha,'result':'PASS',
        'worker_image_id':worker,'runner_image_id':image_id,'installed_containers_preserved':9,
        'prior_advisory_review_preserved':True,'recovered':3,'learned':3,'negative_escalated':3,
        'readback_without_inference_or_submission':True,'gamma_views':visible,
        'post_action_stack_restart':reopened,
        'desktop_browser':{'positive_views':browser['positive_views'],'negative_views':browser['negative_views'],
                           'manifest_sha256':digest(browser)},
        'owner_removed':True,'source_bound_runner':True,'production_authorized':False,
        'concurrency':concurrency,
        'client_autonomous_launcher_qualified':True,'client_cli_without_ci_flags':True,'oci_distribution_qualified':False}
