"""Bounded installed LAB smoke and persistence replay, not real-model remediation."""
import json
import re
import subprocess
import sys
from enterprise_restore_inputs import SOURCE, require

SEEDS=('poc-seed.sql','poc-seed-expanded.sql','poc-seed-datacenter.sql')
BUSINESS="select (select count(*) from aiops.incidents),(select count(*) from aiops.runs),(select count(*) from aiops.evidence),(select count(*) from aiops.execution_receipts)"
TWIN="select (select count(*) from aiops.twin_nodes),(select count(*) from aiops.twin_edges)"
EXPECTED_TWIN=(52,90)
DELTA=(1,2,2,1)

def counts(raw,n):
    require(isinstance(raw,str) and re.fullmatch(r'[0-9]+(?:\|[0-9]+){'+str(n-1)+r'}',raw),'invalid count receipt')
    return tuple(map(int,raw.split('|')))

def boundary_ok(row):
    require(row['classification']=='V3_TEMPORAL_BOUNDARY_RUNTIME' and row['result']=='PASS' and row['production_authorized'] is False
            and re.fullmatch(r'RUN-[A-F0-9]{16}',row['run_id']) and row['workflow_id']==row['run_id']
            and row['activities_completed']==2 and row['core_status']=='BLOCKED' and row['business_stages_passed']==0,'boundary receipt mismatch')

def gamma_ok(row):
    require(row['classification']=='V3_PINNED_GAMMA_HITL_RUNTIME' and row['result']=='PASS' and row['production_authorized'] is False
            and re.fullmatch(r'RUN-[A-F0-9]{16}',row['run_id']),'gamma receipt mismatch')
    require(len(row['evidence'])==2 and len({e['evidence_id'] for e in row['evidence']})==2,'evidence coverage mismatch')
    require([d['decision'] for d in row['decisions']]==['SIMULATE_ONLY','DENY'] and len({d['receipt_id'] for d in row['decisions']})==2,'HITL coverage mismatch')

def qualify_functional(bundle,compose,recheck,healthy,initial, gamma=None):
    """Use only the original signed smoke scripts on the guarded started project."""
    def checked(*args, input_text=None):
        recheck(); healthy()
        result=compose(*args,input_text=input_text) if input_text is not None else compose(*args)
        recheck(); healthy()
        return result
    def sql(query):
        return checked('exec','-T','postgres','psql','-v','ON_ERROR_STOP=1','-U','aiops','-d','aiops','-Atc',query)
    def seed():
        for name in SEEDS:
            checked('exec','-T','postgres','psql','-v','ON_ERROR_STOP=1','-U','aiops','-d','aiops',input_text=(bundle/'sql'/name).read_text())
    def boundary(*args):
        return json.loads(checked('exec','-T','worker','python','-E','-s','-B','-',*args,input_text=(bundle/'poc-temporal-boundary-smoke.py').read_text()))
    if gamma is None:
        def gamma(mode,previous=None):
            env={'PATH':'/usr/bin:/bin:/usr/local/bin','HOME':str(bundle),'LANG':'C','LC_ALL':'C'}
            return json.loads(subprocess.check_output([sys.executable,'-E','-s','-B',str(bundle/'poc-gamma-container-smoke.py'),mode],
                cwd=bundle,env=env,input=json.dumps(previous) if previous is not None else '',text=True,stderr=subprocess.PIPE,timeout=240))
    def gamma_checked(mode,previous=None):
        recheck();healthy(); result=gamma(mode,previous);recheck();healthy();return result
    require(counts(sql(BUSINESS),4)==(0,0,0,0) and counts(sql(TWIN),2)==(0,0),'initial database not fresh')
    seed()
    before=counts(sql(BUSINESS),4); twin=counts(sql(TWIN),2)
    require(before==(1,1,0,0) and twin==EXPECTED_TWIN,'seed inventory mismatch')
    seed()
    require(counts(sql(BUSINESS),4)==before and counts(sql(TWIN),2)==twin,'seed replay changed rows')
    blocked=boundary();boundary_ok(blocked)
    view=gamma_checked('initial');gamma_ok(view)
    require(blocked['run_id']!=view['run_id'],'run identity collision')
    after=counts(sql(BUSINESS),4)
    require(tuple(a-b for a,b in zip(after,before))==DELTA,'business delta mismatch')
    recheck(); require(healthy()==initial,'service identity changed before restart')
    compose('restart','--timeout','20');recheck()
    compose('up','-d','--no-build','--pull','never','--wait','--wait-timeout','300');recheck()
    require(healthy()==initial,'service identity changed after restart')
    replay_boundary=boundary('replay',blocked['run_id']);boundary_ok(replay_boundary)
    replay_gamma=gamma_checked('replay',view);gamma_ok(replay_gamma)
    require(replay_boundary==blocked and replay_gamma==view,'historical receipts changed')
    require(counts(sql(BUSINESS),4)==after and counts(sql(TWIN),2)==twin,'replay changed database rows')
    return {'classification':'ENTERPRISE_INSTALLED_FUNCTIONAL_SMOKE_ONLY','source_sha':SOURCE,'result':'PASS_FUNCTIONAL_SMOKE_REPLAY',
            'twin_nodes':twin[0],'twin_edges':twin[1],'seeds_replayed':3,'business_before':list(before),'business_after':list(after),
            'business_delta':list(DELTA),'boundary':blocked,'gamma':view,'same_receipts_after_restart':True,'same_service_ids':True,
            'production_authorized':False,'real_model_inference_qualified':False,'remediation_qualified':False,'l4_ready':False}
