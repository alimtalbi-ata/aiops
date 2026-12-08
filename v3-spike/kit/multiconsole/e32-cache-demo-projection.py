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


# Separate explicit profile: never silently reinterpret the historical dossier.
NATIVE_ARCHIVE = '593173605c0dde757a8d99d00c59cafc0702f521fb81dac795435ec47b9e4e49'
NATIVE_SOURCE = 'd07a13e9d71990e5db9a064f3936f2c718828897'
NATIVE_RUN = 'RUN-F2C64DBC2B2868E5'


def project_native(path):
    raw = Path(path).read_bytes()
    require(len(raw) == 13705 and hashlib.sha256(raw).hexdigest() == NATIVE_ARCHIVE, 'foreign native archive')
    with zipfile.ZipFile(path) as z:
        require(len(z.namelist()) == len(set(z.namelist())) == 13 and z.testzip() is None, 'native archive inventory')
        def read(name):
            return json.loads(z.read(name))
        cold = read('receiver-proof/receipt.json')
        claim = read('e32-action-claimed/tuple.json')
        joined, canonical, core, terminal = [read('e32-action-proof/'+name+'.json') for name in (
            'joined-cache-receipt','canonical-cache-receipt','core-reconciliation-receipt','core-terminal-readback')]
        require(all(r['source_sha'] == NATIVE_SOURCE and r['production_authorized'] is False
                    for r in (cold, claim, joined, canonical, core, terminal)), 'source or authority')
        require(cold['classification'] == 'V3_ENTERPRISE_CONSOLE_COLD_RECEIVER'
                and cold['result'] == 'PASS' and cold['images'] == 17 and cold['containers'] == 13
                and cold['producer_run'] == claim['producer_run'] == 48046770945
                and cold['receiver_daemon'] == claim['receiver_daemon']
                and claim['action_execution_attested'] is False, 'cold binding')
        require([r['classification'] for r in (joined,canonical,core,terminal)] == [
            'E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY','E32_CACHE_ORIGINAL_SIGNALS_READBACK_ONLY',
            'E32_CORE_RECONCILIATION_RECORDED','E32_CORE_TERMINAL_API_READBACK_ONLY'], 'receipt classes')
        keys = ('run_id','incident_id','review_id','target_id','resource','plan_sha256','action_sha256','verify_record_sha256','component_verdict')
        require(all(joined[k] == canonical[k] for k in keys)
                and all(joined[k] == core[k] == terminal[k] for k in ('run_id','incident_id','component_verdict','temporal_run_id'))
                and joined['run_id'] == NATIVE_RUN
                and joined['verify_record_sha256'] == core['verify_record_sha256']
                and joined['temporal_history_sha256'] == core['temporal_history_sha256'], 'native identity')
        def digest(value):
            return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        require(digest(joined) == canonical['joined_receipt_sha256'] == core['joined_receipt_sha256'] == terminal['joined_receipt_sha256'], 'joined digest')
        require(joined['component_verdict'] == 'RECOVERED'
                and joined['probe_successes'] == {'baseline':5,'incident':0,'after':5}
                and core['status'] == terminal['status'] == 'RESOLVED'
                and core['expected_version'] == 1 and core['final_version'] == terminal['version'] == 4
                and terminal['reconcile_stage'] == 'PASS' and terminal['event_sequence'] == 3, 'terminal outcome')
        signals = canonical['original_signals']
        ids = sorted(s['evidence_id'] for s in signals.values())
        require(set(signals) == {'O001','O002','O003'} and len(set(ids)) == 3
                and ids == core['original_evidence_ids'] == terminal['original_evidence_ids']
                and joined['incident_id'] == 'INC-CI-INGEST-'+core['canonical_batch_sha256'][:32], 'canonical scope')
        require(all(r['learn_eligible'] is False for r in (joined,canonical,core,terminal))
                and canonical['post_action_evidence_created'] is False and canonical['operational_decision'] == 'DENY'
                and core['action_authorized'] is False and core['reconciliation_only'] is True
                and 'canonical_batch_sha256' not in canonical
                and digest(canonical) != core['canonical_receipt_sha256'], 'qualification boundaries')
        return {'classification':'V3_E32_NATIVE_SIGNED_HISTORICAL_DEMO_PROJECTION_ONLY',
                'archive_sha256':NATIVE_ARCHIVE,'artifact_id':16163033766,'receiver_run':48049360131,
                'source_sha':NATIVE_SOURCE,'historical_only':True,'live_runtime_bound':False,
                'native_import_qualified':False,'production_authorized':False,'learn_eligible':False,
                'root_cause':'UNKNOWN','model_latency_ms':None,'model_tokens':None,
                'native_owner_receipt_exported':False,'native_canonical_receipt_exported':False,
                'same_run_browser_capture_qualified':False,
                'case':{**{k:joined[k] for k in keys},'incident_type':canonical['incident_type'],
                        'probe_successes':joined['probe_successes'],'original_signals':signals,
                        'temporal_run_id':joined['temporal_run_id'],'temporal_history_sha256':joined['temporal_history_sha256'],
                        'policy_readback_sha256':joined['policy_readback_sha256'],'admission_id':joined['admission_id'],
                        'operational_decision':'DENY','recorded_core_status':terminal['status'],
                        'recorded_core_version':terminal['version'],'recorded_reconcile_stage':terminal['reconcile_stage'],
                        'recorded_event_sequence':terminal['event_sequence'],
                        'canonical_batch_sha256':core['canonical_batch_sha256'],
                        'historical_canonical_receipt_sha256':digest(canonical),
                        'recorded_native_canonical_receipt_sha256':core['canonical_receipt_sha256'],
                        'recorded_native_owner_receipt_sha256':core['owner_receipt_sha256']}}


if __name__ == '__main__':
    args = sys.argv[1:]
    native = bool(args and args[0] == '--native-signed')
    if native:
        args = args[1:]
    if len(args) != 2:
        raise SystemExit('usage: e32-cache-demo-projection.py [--native-signed] ORIGINAL_ZIP OUTPUT_JSON')
    result = (project_native if native else project)(args[0])
    with Path(args[1]).open('x') as out:
        json.dump(result,out,sort_keys=True,indent=2)
        out.write('\n')
