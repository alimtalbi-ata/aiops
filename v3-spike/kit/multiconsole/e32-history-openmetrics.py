"""Import-ready historical E32 aggregates. Timestamp is archive publication, NOT probe time."""
import argparse
import hashlib
import importlib
import json
from pathlib import Path
from datetime import datetime

PHASES=('baseline','incident','after')
# GitHub metadata of original artifact 16046873955; never an observation time.
ANCHOR='2026-12-07T09:55:34Z'
# created_at of GitHub artifact 16178558750, not an observation timestamp.
NATIVE_ANCHOR='2026-12-08T14:57:55Z'
METRIC='aiops_e32_historical_batch_probe_successes'

def export(archive, output, *, native_signed=False):
    module=importlib.import_module('e32-cache-demo-projection')
    p=(importlib.import_module('e32-negative-demo-projection').project(archive,'sha256:470436d25d0ae351f9f8c5c845b956b2f0854e56d84f03f28a3e8fb6c01fc536') if native_signed else module.project(archive))
    c=p['case']
    anchor=NATIVE_ANCHOR if native_signed else ANCHOR
    stamp=int(datetime.fromisoformat(anchor.replace('Z','+00:00')).timestamp())
    lines=[f'# HELP {METRIC} Historical LAB aggregate; timestamp is archive publication, not probe time.',
           f'# TYPE {METRIC} gauge']
    rows=[]
    for phase in PHASES:
        labels={'run_id':c['run_id'],'incident_type':c['incident_type'],'verdict':c['component_verdict'],
                'phase':phase,'sample':'aggregate','source_sha':p['source_sha'],'scope':'historical_lab'}
        value=c['probe_successes'][phase]
        line=','.join(f'{k}="{v}"' for k,v in sorted(labels.items()))
        lines.append(f'{METRIC}{{{line}}} {value} {stamp}.000')
        rows.append(dict(labels,success=value,observed_at_ms=stamp*1000))
    data=('\n'.join(lines)+'\n# EOF\n').encode()
    output.mkdir(exist_ok=False)
    (output/'historical-probes.om').write_bytes(data)
    r={'classification':'V3_E32_HISTORICAL_AGGREGATE_TSDB_EXPORT_ONLY',
       'source_sha':p['source_sha'],'archive_sha256':p['archive_sha256'],
       'openmetrics_sha256':hashlib.sha256(data).hexdigest(),
       'historical_only':True,'live_runtime_bound':False,'production_authorized':False,
       'native_import_qualified':False,'timestamp_semantics':'ARCHIVE_PUBLICATION_NOT_PROBE_OBSERVATION',
       'archive_publication_at':anchor,'probe_samples':None,'metric_samples':3,'cases':1,
       'first_observed_at_ms':stamp*1000,'last_observed_at_ms':stamp*1000,'rows':rows}
    if native_signed:
        r.update(recorded_core_status=c['core_status'],recorded_core_version=c['core_version'],
                 temporal_run_id=c['temporal_run_id'],receiver_run=p['receiver_run'],original_artifact_id=16178558750)
    (output/'receipt.json').write_text(json.dumps(r,sort_keys=True,indent=2)+'\n')
    return r

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('archive',type=Path);a.add_argument('output',type=Path)
    a.add_argument('--native-signed',action='store_true')
    x=a.parse_args();export(x.archive,x.output,native_signed=x.native_signed)
