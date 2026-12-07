"""Read-only demo projection of the exact signed E32 Cache LAB receipt."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ARCHIVE = '83ff7e474130dbfbe990240577be3a7a901c2933f2d2b428593e049bc21d027a'
SOURCE = '559d6863cefb941b1b184ed08600509214844cbf'
RUN = 'RUN-2EE074F2FDE95DAB'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def project(path):
    raw = Path(path).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == ARCHIVE, 'foreign archive')
    with zipfile.ZipFile(path) as z:
        require(len(z.namelist()) == len(set(z.namelist())) == 11 and z.testzip() is None, 'archive inventory')
        def read(name):
            return json.loads(z.read(name))
        cold = read('receiver-proof/receipt.json')
        joined = read('e32-action-proof/joined-cache-receipt.json')
        canonical = read('e32-action-proof/canonical-cache-receipt.json')
        claim = read('e32-action-claimed/tuple.json')
        require(all(r['source_sha'] == SOURCE and r['production_authorized'] is False for r in (cold, joined, canonical, claim)), 'source or authority')
        require(cold['classification'] == 'V3_ENTERPRISE_CONSOLE_COLD_RECEIVER' and cold['result'] == 'PASS' and cold['images'] == 17 and cold['containers'] == 13 and cold['producer_run'] == claim['producer_run'] == 47780479679 and cold['receiver_daemon'] == claim['receiver_daemon'], 'cold receiver binding')
        require(joined['classification'] == 'E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY' and canonical['classification'] == 'E32_CACHE_ORIGINAL_SIGNALS_READBACK_ONLY', 'receipt classes')
        keys = ('run_id','incident_id','review_id','target_id','resource','plan_sha256','action_sha256','verify_record_sha256','component_verdict')
        require(all(joined[k] == canonical[k] for k in keys) and joined['run_id'] == RUN, 'receipt binding')
        require(hashlib.sha256(json.dumps(joined,sort_keys=True,separators=(',',':')).encode()).hexdigest() == canonical['joined_receipt_sha256'], 'joined digest')
        require(joined['component_verdict'] == 'RECOVERED' and joined['probe_successes'] == {'baseline':5,'incident':0,'after':5}, 'measured outcome')
        signals = canonical['original_signals']
        require(set(signals) == {'O001','O002','O003'} and len({s['evidence_id'] for s in signals.values()}) == 3, 'original signals')
        require(joined['learn_eligible'] is canonical['learn_eligible'] is canonical['post_action_evidence_created'] is False and canonical['operational_decision'] == 'DENY', 'scope')
        return {'classification':'V3_E32_CACHE_HISTORICAL_DEMO_PROJECTION_ONLY','archive_sha256':ARCHIVE,'artifact_id':16046873955,'receiver_run':47792973691,'source_sha':SOURCE,'historical_only':True,'live_runtime_bound':False,'native_import_qualified':False,'production_authorized':False,'learn_eligible':False,'raw_receipts_exported':False,'model_latency_ms':None,'root_cause':'UNKNOWN','case':{**{k:joined[k] for k in keys},'incident_type':canonical['incident_type'],'probe_successes':joined['probe_successes'],'original_signals':signals,'temporal_history_sha256':joined['temporal_history_sha256'],'policy_readback_sha256':joined['policy_readback_sha256'],'admission_id':joined['admission_id'],'operational_decision':'DENY'}}


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('usage: e32-cache-demo-projection.py ORIGINAL_ZIP OUTPUT_JSON')
    result = project(sys.argv[1])
    with Path(sys.argv[2]).open('x') as out:
        json.dump(result,out,sort_keys=True,indent=2)
        out.write('\n')
