"""Offline LAB evidence crosswalk for the proposed product topology V2.
Not a product release gate, registry attestation, or Compose security audit.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile

RUNTIME = frozenset('core twin evidence policy temporal worker gamma postgres temporal-postgres'.split())
QUALIFICATION = frozenset(('e17-target', 'capacity-client'))
CAPABILITIES = {'core': 'core', 'twin': 'twin', 'evidence': 'evidence',
                'policy': 'policy', 'temporal': 'temporal', 'worker': 'worker',
                'desktop': 'gamma', 'hitl': 'gamma', 'application_state': 'postgres',
                'orchestration_state': 'temporal-postgres'}
MAX_MEMBER = 64 * 1024**2

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()

def unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, 'duplicate JSON key')
        obj[key] = value
    return obj

def document(raw):
    return json.loads(raw, object_pairs_hook=unique)

def read(archive, name):
    matches = [i for i in archive.infolist() if i.filename == name]
    require(len(matches) == 1 and 0 < matches[0].file_size <= MAX_MEMBER, 'missing, duplicate or oversized member: ' + name)
    return archive.read(matches[0])

def audit(producer, signed, cold, expected_source):
    require(isinstance(expected_source, str) and re.fullmatch('[a-f0-9]{40}', expected_source), 'exact CI source required')
    bom_raw = read(producer, 'distribution-bom/image-bom.json')
    index_raw = read(signed, 'sbom/index.json')
    statement_raw = read(signed, 'auth/manifest.json')
    bom, index, statement = map(document, (bom_raw, index_raw, statement_raw))
    status = document(read(cold, 'lab-release-status.json'))
    hitl = document(read(cold, 'e17-hitl-sqlite-restore.json'))
    cold_bom = document(read(cold, 'e17-bom/image-bom.json'))
    for obj in (bom, index, statement, status, hitl, cold_bom):
        require(obj['source_sha'] == expected_source and obj['production_authorized'] is False, 'wrong source or authorization')
    require(bom['classification'] == 'DISPOSABLE_POC_E17_CAPACITY_IMAGE_BOM' and type(bom['schema_version']) is int and bom['schema_version'] == 1, 'wrong LAB BOM')
    require(set(bom['images']) == RUNTIME | QUALIFICATION, 'wrong distribution inventory')
    require(set(cold_bom['images']) == RUNTIME | {'e17-target'}, 'wrong cold inventory')
    require(all(bom['images'][k] == v for k,v in cold_bom['images'].items()), 'cold image identity mismatch')
    require(index['classification'] == 'V3_E17_LAB_SBOM_INDEX' and index['result'] == 'PASS' and index['vulnerability_scan'] == 'NOT_RUN', 'wrong SBOM scope')
    require(set(index['images']) == set(bom['images']), 'wrong SBOM inventory')
    require(statement['classification'] == 'V3_E17_LAB_DISTRIBUTION' and statement['schema_version'] == 3, 'wrong distribution statement')
    require(index['bom_sha256'] == statement['bom_sha256'] == status['bom_sha256'] == sha(bom_raw), 'BOM digest mismatch')
    require(statement['sbom_index_sha256'] == status['sbom_index_sha256'] == sha(index_raw), 'index digest mismatch')
    require(read(cold, 'distribution-proof/sbom/index.json') == index_raw and read(cold, 'distribution-proof/auth/manifest.json') == statement_raw, 'cold statement mismatch')
    images = {}
    for name,row in sorted(bom['images'].items()):
        ref = row['reference']
        require(re.fullmatch(r'127\.0\.0\.1:[0-9]{1,5}/aiops-v3/' + re.escape(name) + r'@sha256:[a-f0-9]{64}', ref), 'not an exact LAB image reference')
        require(row['os'] == 'linux' and row['architecture'] == 'amd64' and ref.endswith('@'+row['manifest_digest']), 'image identity mismatch')
        report_raw = read(signed, 'sbom/'+name+'.spdx.json')
        report = document(report_raw)
        packages = report['packages']
        require(report['spdxVersion'] in ('SPDX-2.2','SPDX-2.3') and isinstance(packages,list) and 0 < len(packages) <= 100000, 'invalid SPDX inventory')
        ids = [p['SPDXID'] for p in packages]
        require(all(isinstance(i,str) and i.startswith('SPDXRef-') for i in ids) and len(ids) == len(set(ids)), 'duplicate or invalid SPDX IDs')
        expected = {k:row[k] for k in ('reference','manifest_digest','config_digest','engine_image_id')}
        expected.update(report_sha256=sha(report_raw),packages=len(packages))
        require(index['images'][name] == expected, 'SBOM image mismatch: '+name)
        images[name] = {'scope':'RUNTIME' if name in RUNTIME else 'QUALIFICATION_ONLY', **expected}
    require(status['classification']=='V3_LAB_RELEASE_STATUS' and status['lab_installation']=='PASS' and status['hitl_topology']=='EMBEDDED_IN_GAMMA' and status['product_bom']=='NOT_QUALIFIED' and status['vulnerability_scan']=='NOT_RUN', 'invalid LAB status')
    require(hitl['classification']=='V3_E17_HITL_SQLITE_RESTORE_CAMPAIGN' and hitl['result']=='PASS' and hitl['atomic_multistore_recovery'] is False, 'invalid HITL scope')
    episodes = hitl['episodes']
    require(len(episodes)==2 and len({e['run_id'] for e in episodes})==2 and len({e['approval_receipt_id'] for e in episodes})==2, 'HITL episode identity')
    for e in episodes:
        require(e['result']=='PASS' and all(e[k] is True for k in ('distinct_file','source_unchanged','old_approval_rejected','reservation_replay_blocked')) and e['production_authorized'] is False and e['atomic_multistore_recovery'] is False, 'HITL restore fence')
    return {'classification':'V3_PRODUCT_TOPOLOGY_V2_CANDIDATE_EVIDENCE', 'source_sha':expected_source,
            'result':'PASS_LAB_CROSSWALK_ONLY', 'runtime_image_count':len(RUNTIME), 'qualification_image_count':len(QUALIFICATION),
            'capabilities':CAPABILITIES, 'images':images, 'package_entries':sum(v['packages'] for v in images.values()),
            'hitl_restore_episodes':len(episodes), 'bom_sha256':sha(bom_raw), 'sbom_index_sha256':sha(index_raw),
            'signature_reverified':False, 'runtime_compose_verified':False, 'atomic_multistore_recovery':False,
            'contract_migration_approved':False, 'product_bom':'NOT_QUALIFIED', 'vulnerability_scan':'NOT_RUN', 'production_authorized':False}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('producer','signed','cold'):
        p.add_argument(name,type=Path)
    p.add_argument('--source',required=True)
    a = p.parse_args()
    with ZipFile(a.producer) as producer, ZipFile(a.signed) as signed, ZipFile(a.cold) as cold:
        print(json.dumps(audit(producer,signed,cold,a.source),sort_keys=True,indent=2))

if __name__ == '__main__':
    main()
