"""Export recorded LAB probe batches, without replay or live scrape impersonation."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path
import re
import sys
import zipfile

PINNED_ARCHIVE = 'b67a1676ae4d2deb0aa899d40c1add80e5659b99ceffd38f7482a7b2a36415e5'
PINNED_SOURCE = 'c1e4a4f4b371fcdf7b9ce409b401d99fc668e09d'
CAMPAIGN_ARCHIVE = 'd29de7dcd026e559444d59dd5388a5fcfbf91d1c7af3addf22701ad94f687aad'
CAMPAIGN_SOURCE = 'cd6e3dba6dd20b5295c1d80f69829d1dd7cad337'
CONSOLE_ARCHIVE = '079801ae93dca9d1efaad5921d0425a6f227da19dc49dafa408a3f8c8d69a883'
CONSOLE_SOURCE = '459032dc5a0c4ee6730b702cf72f646071d36ae4'
PHASES = ('baseline', 'incident', 'after')
METRICS = {'aiops_history_probe_success': 'Recorded LAB probe result, one for success, zero for unavailable.',
           'aiops_history_probe_duration_seconds': 'Recorded LAB probe elapsed time in seconds.'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def epoch_ms(value):
    require(isinstance(value, str) and value.endswith('Z'), 'UTC batch timestamp')
    dt = datetime.fromisoformat(value[:-1] + '+00:00')
    delta = dt - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return delta.days * 86400000 + delta.seconds * 1000 + delta.microseconds // 1000


def load_campaign(raw):
    binding = importlib.import_module('same-runtime-measured-binding')
    with zipfile.ZipFile(__import__('io').BytesIO(raw)) as z:
        def read(name):
            return json.loads(z.read(name))
        report = read('enterprise-worker-report.json')
        restart = read('enterprise-restart-report.json')
        b = binding.project(report, restart, CAMPAIGN_SOURCE)
        require(b == read('enterprise-measured-binding.json'), 'campaign binding changed')
        glpi = read('glpi-proof/historical-receipt.json')
        mm = read('mm-proof/historical-receipt.json')
        temporal = read('enterprise-temporal-readback.json')
        gamma = read('enterprise-gamma-captures/receipt.json')
        for r in (glpi, mm, temporal, gamma):
            require(r['result'] == 'PASS' and r['source_sha'] == CAMPAIGN_SOURCE
                    and r['production_authorized'] is False, 'console receipt')
        for r in (glpi, mm):
            require(r['same_campaign_runtime_verified'] is True
                    and r['report_sha256'] == b['report_sha256']
                    and r['restart_sha256'] == b['restart_sha256']
                    and r['binding_sha256'] == binding.digest(b)
                    and r['service_ids'] == b['service_ids'], 'console campaign identity')
        def identity(c, evidence):
            return (c['incident_id'], c['comparison_run_id'], c['incident_type'], c['verdict'],
                    {e['evidence_id']: e['payload_hash'] for e in evidence})
        canonical = {c['run_id']: identity(c,c['original_evidence']+c['comparison_evidence']) for c in b['cases']}
        require(len(canonical)==6 and len(glpi['tickets'])==len(mm['cases'])==6, 'case inventory')
        require(canonical == {c['run_id']:identity(c,c['evidence']) for c in glpi['tickets']}
                == {c['run_id']:identity(c,c['evidence']) for c in mm['cases']}, 'ITSM ChatOps identity')
        require({c['run_id']:c['text_sha256'] for c in glpi['tickets']}
                == {c['run_id']:c['text_sha256'] for c in mm['cases']}
                and mm['canonical_tables_unchanged']==6 and mm['execution_submitted'] is False, 'ChatOps readback')
        require(temporal['report_sha256']==b['report_sha256'] and temporal['new_actions']==temporal['new_workflows']==0
                and {(c['run_id'],c['history_sha256'],c['verdict']) for c in b['cases']}
                == {(c['run_id'],c['history_sha256'],c['verdict']) for c in temporal['workflows']}, 'Temporal identity')
        require(gamma['captures']==72 and gamma['no_response_fixtures'] is True
                and {(c['run_id'],c['comparison_run_id'],c['verdict']) for c in gamma['cases']}
                == {(c['run_id'],c['comparison_run_id'],c['verdict']) for c in b['cases']}, 'GAMMA identity')
        projected = []
        for c in b['cases']:
            projected.append({**c,'measurements':{k:{'success':sum(s['status']=='SUCCESS' for s in v['samples']),
                          'total':len(v['samples'])} for k,v in c['measurements'].items()}})
        return report, {'source_sha':CAMPAIGN_SOURCE,'cases':projected}, {
            'campaign_report_sha256':b['report_sha256'],'campaign_binding_sha256':binding.digest(b),
            'same_recorded_runs_across_gamma_glpi_mattermost_temporal':True,
            'campaign_workflow_run':47531239748,'campaign_artifact_id':15937889083}


def export(archive, expected_sha, output):
    require(expected_sha in (PINNED_ARCHIVE,CAMPAIGN_ARCHIVE,CONSOLE_ARCHIVE), 'pinned historical archive required')
    raw = archive.read_bytes()
    require(sha(raw) == expected_sha, 'archive identity')
    provenance = {}
    if expected_sha == CAMPAIGN_ARCHIVE:
        report, verified, provenance = load_campaign(raw)
    else:
        console = expected_sha == CONSOLE_ARCHIVE
        verified = importlib.import_module('measured-demo-projection').project(archive, expected_sha)
        require(verified['source_sha'] == (CONSOLE_SOURCE if console else PINNED_SOURCE) and verified['historical_only'] is True
                and verified['live_runtime_bound'] is False and verified['production_authorized'] is False, 'historical scope')
        require(sha(archive.read_bytes()) == expected_sha, 'archive changed during verification')
        with zipfile.ZipFile(archive) as z:
            report = json.loads(z.read(('business/' if console else 'enterprise-runtime/')+'enterprise-worker-report.json'))
        if console:
            provenance = {'campaign_workflow_run':47657470139,'campaign_artifact_id':15991870327,
                          'same_recorded_runs_across_gamma_glpi_mattermost_temporal':False}
    source = verified['source_sha']
    indexed = {c['run_id']: c for c in verified['cases']}
    n = 2 if expected_sha == CONSOLE_ARCHIVE else 6
    require(len(indexed) == n and len(report['cases']) == n, 'case inventory')
    rows = []
    for c in report['cases']:
        rid = c['run_id']; p = indexed[rid]; v = c['verify']['record']['verification']
        require(re.fullmatch(r'RUN-[A-F0-9]{16}', rid) and v['run_id'] == rid and v['incident_id'] == p['incident_id']
                and c['incident_type'] == p['incident_type'] and v['component_verdict'] == p['verdict'], 'case binding')
        require(set(v['measurements']) == set(PHASES), 'phase inventory')
        previous = -1
        for phase in PHASES:
            batch = v['measurements'][phase]
            stamp = epoch_ms(batch['observed_at'])
            require(stamp >= previous, 'batch chronology')
            previous = stamp
            samples = batch['samples']
            require(len(samples) == 5, 'probe inventory')
            for i, sample in enumerate(samples, 1):
                require(sample['status'] in ('SUCCESS', 'UNAVAILABLE') and type(sample['elapsed_ns']) is int
                        and 0 <= sample['elapsed_ns'] <= 60000000000, 'probe sample')
                rows.append(dict(run_id=rid, incident_id=p['incident_id'], incident_type=p['incident_type'],
                                 verdict=p['verdict'], phase=phase, sample=i, observed_at=batch['observed_at'],
                                 observed_at_ms=stamp, success=int(sample['status']=='SUCCESS'), elapsed_ns=sample['elapsed_ns']))
            require(sum(r['success'] for r in rows if r['run_id'] == rid and r['phase'] == phase)
                    == p['measurements'][phase]['success'], 'projected measurement mismatch')
    require(len(rows) == 15*n and len({(r['run_id'], r['phase'], r['sample']) for r in rows}) == 15*n, 'unique samples')
    lines = []
    for metric, help_text in METRICS.items():
        lines.extend((f'# HELP {metric} {help_text}', f'# TYPE {metric} gauge'))
        for r in sorted(rows, key=lambda x: (x['observed_at_ms'],x['run_id'],x['phase'],x['sample'])):
            # The receipt timestamps the batch, not each individual probe. A distinct
            # phase and sample label preserves all probes even within the same ms.
            labels = {k: str(r[k]) for k in ('run_id','incident_type','verdict','phase','sample')}
            labels['source_sha'] = source
            labels['scope'] = 'historical_lab'
            require(all(re.fullmatch(r'[A-Za-z0-9_\-]+', val) for val in labels.values()), 'unsafe label')
            text = ','.join(f'{k}="{val}"' for k,val in sorted(labels.items()))
            value = str(r['success']) if metric.endswith('_success') else f'{r["elapsed_ns"] / 1e9:.9f}'
            seconds, millis = divmod(r['observed_at_ms'],1000)
            lines.append(f'{metric}{{{text}}} {value} {seconds}.{millis:03d}')
    encoded = ('\n'.join(lines)+'\n# EOF\n').encode()
    output.mkdir(exist_ok=False)
    (output/'historical-probes.om').write_bytes(encoded)
    receipt = {'classification':'V3_MEASURED_HISTORY_OPENMETRICS_EXPORT','source_sha':source,
               **provenance,
               'archive_sha256':expected_sha,'openmetrics_sha256':sha(encoded),'historical_only':True,
               'live_runtime_bound':False,'production_authorized':False,'native_import_qualified':False,
               'timestamp_semantics':'RECORDED_BATCH_UTC_TRUNCATED_TO_MILLISECONDS_NOT_INDIVIDUAL_PROBE_TIME',
               'probe_samples':15*n,'metric_samples':30*n,'cases':n,'first_observed_at_ms':min(r['observed_at_ms'] for r in rows),
               'last_observed_at_ms':max(r['observed_at_ms'] for r in rows),'rows':rows}
    (output/'receipt.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    return receipt


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('archive',type=Path); a.add_argument('sha256'); a.add_argument('output',type=Path)
    args = a.parse_args(); r = export(args.archive,args.sha256,args.output)
    print(json.dumps({k:v for k,v in r.items() if k != 'rows'},sort_keys=True))
