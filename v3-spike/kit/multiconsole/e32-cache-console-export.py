"""Console-ready historical E32 dossier and aggregate probe metrics, no writes to services."""
import argparse
import hashlib
import importlib
import json
from pathlib import Path


def export(archive, output, *, native_signed=False):
    module = importlib.import_module('e32-cache-demo-projection')
    p = (module.project_native if native_signed else module.project)(archive)
    c = p['case']
    rid = c['run_id']
    phases = ('baseline', 'incident', 'after')
    lines = ['HISTORICAL LAB — NOT A LIVE INCIDENT', 'Run: '+rid,
             'Incident: '+c['incident_id'], 'Target: '+c['resource'],
             'Type: '+c['incident_type'], 'Source SHA: '+p['source_sha'],
             'Archive SHA-256: '+p['archive_sha256'], '', 'PHYSICAL VERIFY (SUCCESS / TOTAL)']
    lines += [f'{phase.upper()}: {c["probe_successes"][phase]}/5' for phase in phases]
    lines += ['Verdict: '+c['component_verdict'], 'Root cause: UNKNOWN',
              'Model latency and tokens: NOT EXPORTED', '', 'RECORDED LAB RECEIPTS',
              'Admission: '+c['admission_id'], 'Policy readback SHA-256: '+c['policy_readback_sha256'],
              'Action SHA-256: '+c['action_sha256'], 'Temporal history SHA-256: '+c['temporal_history_sha256'],
              'Verify SHA-256: '+c['verify_record_sha256'], '', 'ORIGINAL EVIDENCE REFERENCES']
    if native_signed:
        lines += ['Recorded Core status: '+c['recorded_core_status']+' / version '+str(c['recorded_core_version']),
                  'Reconcile: '+c['recorded_reconcile_stage']+' / event '+str(c['recorded_event_sequence']),
                  'Temporal native run: '+c['temporal_run_id'],
                  'Native owner and canonical receipts: NOT EXPORTED',
                  'Historical canonical digest differs from recorded native digest.', '']
    for alias, e in sorted(c['original_signals'].items()):
        lines.append(f'{alias}: {e["evidence_id"]} {e["payload_hash"]}')
    lines += ['', 'Learn: NOT ELIGIBLE', 'Operational decision: DENY',
              'No live action, native import, or production authorization attested.']
    text = '\n'.join(lines)
    dossier = {'classification':'V3_E32_CACHE_HISTORICAL_CONSOLE_DOSSIER_ONLY',
               'source_sha':p['source_sha'],'archive_sha256':p['archive_sha256'],
               'historical_only':True,'live_runtime_bound':False,'native_import_qualified':False,
               'production_authorized':False,'learn_eligible':False,'run_id':rid,
               'glpi':{'name':'[HISTORICAL LAB] '+c['incident_type']+' — '+c['component_verdict']+' — '+rid,'content':text},
               'mattermost':{'response_type':'ephemeral','text':text},
               'text_sha256':hashlib.sha256(text.encode()).hexdigest()}
    if native_signed:
        dossier.update(classification='V3_E32_NATIVE_SIGNED_HISTORICAL_CONSOLE_DOSSIER_ONLY',
                       recorded_core_status=c['recorded_core_status'], recorded_core_version=c['recorded_core_version'],
                       temporal_run_id=c['temporal_run_id'], same_run_browser_capture_qualified=False)
    metric = 'aiops_e32_historical_batch_probe_successes'
    metrics = [f'# HELP {metric} Recorded LAB batch success count; no live health or original timestamp implied.',f'# TYPE {metric} gauge']
    for phase in phases:
        metrics.append(f'{metric}{{run_id="{rid}",phase="{phase}",scope="historical_lab"}} {c["probe_successes"][phase]}')
    metrics.append('# EOF')
    encoded = ('\n'.join(metrics)+'\n').encode()
    output = Path(output)
    output.mkdir(exist_ok=False)
    for name,obj in [('gamma-case.json',p),('console-dossier.json',dossier),('receipt.json',{
        'classification':('V3_E32_NATIVE_SIGNED_HISTORICAL_CONSOLE_EXPORT_ONLY' if native_signed else 'V3_E32_HISTORICAL_CONSOLE_EXPORT_ONLY'),'source_sha':p['source_sha'],
        'archive_sha256':p['archive_sha256'],'run_id':rid,'historical_only':True,'live_runtime_bound':False,
        'native_import_qualified':False,'production_authorized':False,'metric_samples':3,
        'timestamp_semantics':'NOT_EXPORTED_NO_ORIGINAL_TIMESTAMP','openmetrics_sha256':hashlib.sha256(encoded).hexdigest(),
        'text_sha256':dossier['text_sha256']})]:
        (output/name).write_text(json.dumps(obj,sort_keys=True,indent=2)+'\n',encoding='utf-8')
    (output/'historical-batches.om').write_bytes(encoded)
    return dossier


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--native-signed',action='store_true')
    args = parser.parse_args()
    export(args.archive,args.output,native_signed=args.native_signed)
