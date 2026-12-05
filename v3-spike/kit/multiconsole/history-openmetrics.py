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


def export(archive, expected_sha, output):
    require(expected_sha == PINNED_ARCHIVE, 'pinned historical archive required')
    verified = importlib.import_module('measured-demo-projection').project(archive, expected_sha)
    require(verified['source_sha'] == PINNED_SOURCE and verified['historical_only'] is True
            and verified['live_runtime_bound'] is False and verified['production_authorized'] is False, 'historical scope')
    raw = archive.read_bytes()
    require(sha(raw) == expected_sha, 'archive changed during verification')
    with zipfile.ZipFile(archive) as z:
        report = json.loads(z.read('enterprise-runtime/enterprise-worker-report.json'))
    indexed = {c['run_id']: c for c in verified['cases']}
    require(len(indexed) == 6 and len(report['cases']) == 6, 'case inventory')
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
    require(len(rows) == 90 and len({(r['run_id'], r['phase'], r['sample']) for r in rows}) == 90, 'unique samples')
    lines = []
    for metric, help_text in METRICS.items():
        lines.extend((f'# HELP {metric} {help_text}', f'# TYPE {metric} gauge'))
        for r in sorted(rows, key=lambda x: (x['observed_at_ms'],x['run_id'],x['phase'],x['sample'])):
            # The receipt timestamps the batch, not each individual probe. A distinct
            # phase and sample label preserves all probes even within the same ms.
            labels = {k: str(r[k]) for k in ('run_id','incident_type','verdict','phase','sample')}
            labels['source_sha'] = PINNED_SOURCE
            labels['scope'] = 'historical_lab'
            require(all(re.fullmatch(r'[A-Za-z0-9_\-]+', val) for val in labels.values()), 'unsafe label')
            text = ','.join(f'{k}="{val}"' for k,val in sorted(labels.items()))
            value = str(r['success']) if metric.endswith('_success') else f'{r["elapsed_ns"] / 1e9:.9f}'
            seconds, millis = divmod(r['observed_at_ms'],1000)
            lines.append(f'{metric}{{{text}}} {value} {seconds}.{millis:03d}')
    encoded = ('\n'.join(lines)+'\n# EOF\n').encode()
    output.mkdir(exist_ok=False)
    (output/'historical-probes.om').write_bytes(encoded)
    receipt = {'classification':'V3_MEASURED_HISTORY_OPENMETRICS_EXPORT','source_sha':PINNED_SOURCE,
               'archive_sha256':expected_sha,'openmetrics_sha256':sha(encoded),'historical_only':True,
               'live_runtime_bound':False,'production_authorized':False,'native_import_qualified':False,
               'timestamp_semantics':'RECORDED_BATCH_UTC_TRUNCATED_TO_MILLISECONDS_NOT_INDIVIDUAL_PROBE_TIME',
               'probe_samples':90,'metric_samples':180,'cases':6,'first_observed_at_ms':min(r['observed_at_ms'] for r in rows),
               'last_observed_at_ms':max(r['observed_at_ms'] for r in rows),'rows':rows}
    (output/'receipt.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    return receipt


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('archive',type=Path); a.add_argument('sha256'); a.add_argument('output',type=Path)
    args = a.parse_args(); r = export(args.archive,args.sha256,args.output)
    print(json.dumps({k:v for k,v in r.items() if k != 'rows'},sort_keys=True))
