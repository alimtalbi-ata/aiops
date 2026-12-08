"""Console-ready historical E32 dossier and aggregate probe metrics, no writes to services."""
import argparse
import hashlib
import importlib
import json
from pathlib import Path


def export(archive, output, expected_zip_sha256):
    p = importlib.import_module('e32-negative-demo-projection').project(archive, expected_zip_sha256)
    c = p['case']
    rid = c['run_id']
    phases = ('baseline', 'incident', 'after')
    lines = ['HISTORICAL LAB — NOT A LIVE INCIDENT', 'Run: '+rid,
             'Incident: '+c['incident_id'], 'Target: '+c['resource'],
             'Temporal execution: '+c['temporal_run_id'],
             'Type: '+c['incident_type'], 'Source SHA: '+p['source_sha'],
             'Archive SHA-256: '+p['archive_sha256'], '', 'PHYSICAL VERIFY (SUCCESS / TOTAL)']
    lines += [f'{phase.upper()}: {c["probe_successes"][phase]}/5' for phase in phases]
    lines += ['Verdict: '+c['component_verdict'], 'Core terminal state: '+c['core_status'],
              'Core version: '+str(c['core_version']), 'Reconcile: '+c['reconcile_stage'], 'Root cause: UNKNOWN',
              'Model latency and tokens: NOT EXPORTED', '', 'RECORDED LAB RECEIPTS',
              'Admission: '+c['admission_id'], 'Policy readback SHA-256: '+c['policy_readback_sha256'],
              'Action SHA-256: '+c['action_sha256'], 'Temporal history SHA-256: '+c['temporal_history_sha256'],
              'Verify SHA-256: '+c['verify_record_sha256'], '', 'ORIGINAL EVIDENCE REFERENCES']
    for alias, e in sorted(c['original_signals'].items()):
        lines.append(f'{alias}: {e["evidence_id"]} {e["payload_hash"]}')
    lines += ['', 'Learn: NOT ELIGIBLE', 'Operational decision: DENY',
              'No live action, native import, or production authorization attested.']
    text = '\n'.join(lines)
    dossier = {'classification':'V3_E32_NEGATIVE_HISTORICAL_CONSOLE_DOSSIER_ONLY',
               'source_sha':p['source_sha'],'archive_sha256':p['archive_sha256'],
               'historical_only':True,'live_runtime_bound':False,'native_import_qualified':False,
               'production_authorized':False,'learn_eligible':False,'run_id':rid,
               'incident_id':c['incident_id'],'temporal_run_id':c['temporal_run_id'],
               'core_status':c['core_status'],'component_verdict':c['component_verdict'],
               'n8n':{'mode':'historical_readback_only','run_id':rid,'incident_id':c['incident_id'],
                      'temporal_run_id':c['temporal_run_id'],'core_status':c['core_status'],
                      'component_verdict':c['component_verdict'],'notification_authorized':False},
               'glpi':{'name':'[HISTORICAL LAB] '+c['incident_type']+' — '+c['component_verdict']+' — '+rid,'content':text},
               'mattermost':{'response_type':'ephemeral','text':text},
               'text_sha256':hashlib.sha256(text.encode()).hexdigest()}
    metric = 'aiops_e32_historical_batch_probe_successes'
    metrics = [f'# HELP {metric} Recorded LAB batch success count; no live health or original timestamp implied.',f'# TYPE {metric} gauge']
    for phase in phases:
        metrics.append(f'{metric}{{run_id="{rid}",phase="{phase}",verdict="NOT_RECOVERED",scope="historical_lab"}} {c["probe_successes"][phase]}')
    metrics.append('# EOF')
    encoded = ('\n'.join(metrics)+'\n').encode()
    output = Path(output)
    output.mkdir(exist_ok=False)
    for name,obj in [('gamma-case.json',p),('console-dossier.json',dossier),('receipt.json',{
        'classification':'V3_E32_NEGATIVE_HISTORICAL_CONSOLE_EXPORT_ONLY','source_sha':p['source_sha'],
        'archive_sha256':p['archive_sha256'],'run_id':rid,'historical_only':True,'live_runtime_bound':False,
        'incident_id':c['incident_id'],'temporal_run_id':c['temporal_run_id'],'core_status':c['core_status'],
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
    parser.add_argument('--expected-zip-sha256',required=True)
    args = parser.parse_args()
    export(args.archive,args.output,args.expected_zip_sha256)
