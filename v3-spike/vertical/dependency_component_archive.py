"""Bounded archive codec for measured dependency proxies, not live Worker proof."""
import hashlib
import json
import re
from datetime import datetime
from lab_service_dependency_fixtures import KINDS, N, verify_component

ROOTS = {'CACHE_CONNECTION_FAILURE': 'NODE-CI-ENT-CACHE-PAY',
         'BROKER_CONSUMER_FAILURE': 'NODE-CI-ENT-QUEUE-CRM'}
SOURCE = 'lab-dependency-archive'
PHASES = ('baseline', 'incident', 'after')
STATUS = ('SUCCESS', 'UNAVAILABLE', 'INVALID_RESPONSE')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def timestamp(value):
    require(isinstance(value, str) and datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ').strftime('%Y-%m-%dT%H:%M:%SZ') == value, 'noncanonical archive time')


def validate_receipt(r):
    require(type(r) is dict and set(r) == {'incident_type','classification','target_id',*PHASES,'verdict','controller_restorations','worker_executions','policy_admissions','production_authorized','operational_decision','vendor_connection'}, 'invalid receipt fields')
    kind = r['incident_type']
    require(isinstance(kind, str) and kind in ROOTS and r['classification'] == KINDS[kind], 'wrong component')
    require(isinstance(r['target_id'], str) and re.fullmatch('[a-f0-9]{32}', r['target_id']) is not None, 'invalid target')
    require(type(r['controller_restorations']) is int and r['controller_restorations'] in (0,1) and all(type(r[k]) is int and r[k] == 0 for k in ('worker_executions','policy_admissions')) and r['production_authorized'] is False and r['vendor_connection'] is False and r['operational_decision'] == 'DENY', 'invalid authority')
    verdict = verify_component(kind, *(r[p] for p in PHASES))
    require(r['verdict'] == verdict, 'verdict mismatch')
    require(all(s['elapsed_ns'] <= 60_000_000_000 for p in PHASES for s in r[p]['samples']), 'unbounded archive sample')
    return verdict


def archive_rows(receipt, stamp):
    """Prepare three normal ingestion events; all samples remain lossless."""
    timestamp(stamp)
    validate_receipt(receipt)
    root = ROOTS[receipt['incident_type']]
    h = digest(receipt)
    result = []
    for phase in PHASES:
        message = encode({'h':h,'p':phase,'t':receipt['target_id'],'r':receipt['controller_restorations'],
                          's':[[STATUS.index(s['status']),s['elapsed_ns']] for s in receipt[phase]['samples']]})
        require(len(message) <= 256, 'archive exceeds event bound')
        result.append({'id':f'dep-{h[:32]}-{phase}', 'kind':'event','source':SOURCE,'resource':root,
                       'tenant':'synthetic-demo','synthetic':True,'severity':'critical' if phase=='incident' else 'warning',
                       'enterprise':{'asset_id':root,'occurred_at':stamp,'message':message}})
    return result


def read_archive(signals, root):
    """Rebuild the receipt from server-owned normalized signal readback."""
    require(type(signals) is list and len(signals) == 3 and root in ROOTS.values(), 'invalid archive scope')
    kind = next(k for k,v in ROOTS.items() if v == root)
    phases, identity = {}, None
    for sig in signals:
        require(type(sig) is dict and sig.get('source') == 'event:'+SOURCE and not set(sig)-{'event_id','source','sha256','enterprise'}, 'invalid archive signal')
        ent = sig['enterprise']
        require(type(ent) is dict and set(ent) == {'asset_id','occurred_at','message'} and ent['asset_id'] == root, 'invalid archive resource')
        timestamp(ent['occurred_at'])
        require(type(ent['message']) is str and len(ent['message']) <= 256, 'invalid archive message')
        data = json.loads(ent['message'])
        require(type(data) is dict and set(data) == {'h','p','t','r','s'} and encode(data) == ent['message'], 'invalid archive format')
        phase = data['p']
        require(isinstance(phase,str) and phase in PHASES and phase not in phases, 'invalid phase')
        require(type(data['h']) is str and re.fullmatch('[a-f0-9]{64}',data['h']) is not None and sig.get('event_id') == f"dep-{data['h'][:32]}-{phase}", 'archive identity mismatch')
        require(type(data['r']) is int and data['r'] in (0,1) and isinstance(data['t'],str) and re.fullmatch('[a-f0-9]{32}',data['t']) is not None, 'invalid archive target or restoration')
        key = (data['h'],data['t'],data['r'],ent['occurred_at'])
        require(identity is None or identity == key, 'mixed archive identity')
        identity = key
        require(type(data['s']) is list and len(data['s']) == N, 'invalid sample count')
        samples = []
        for sample in data['s']:
            require(type(sample) is list and len(sample)==2 and type(sample[0]) is int and 0 <= sample[0] < len(STATUS), 'invalid sample encoding')
            samples.append({'status':STATUS[sample[0]],'elapsed_ns':sample[1]})
        count = sum(s['status']=='SUCCESS' for s in samples)
        phases[phase] = {'samples':samples,'successes':count,'failures':N-count}
    h, target, restored, stamp = identity
    verdict = verify_component(kind, *(phases[p] for p in PHASES))
    receipt = {'incident_type':kind,'classification':KINDS[kind],'target_id':target,**phases,
               'verdict':verdict,'controller_restorations':restored,'worker_executions':0,'policy_admissions':0,
               'production_authorized':False,'operational_decision':'DENY','vendor_connection':False}
    validate_receipt(receipt)
    require(digest(receipt) == h, 'archive receipt digest mismatch')
    return receipt, stamp, h
