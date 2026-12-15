"""Read-only V4 support validation; external digest required, no install admission."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import zipfile

PROPOSAL = 'sha256:bc98fa236c3effb71245e4063aa525d34ff1fb7ba5e56711cd996339879df3e7'
PROVENANCE = 'sha256:08eda5f260e8ba248d79d149bef205f6b4d0568f7ac3efe3d95710b1c62a14a7'
RECEIVER = 'sha256:b1727a313747e5db8d5eaf9daf145e102325d15a1d3a0464c98d1919612b8a48'
PRODUCER = 'sha256:22da56ee2a2ec59b6df252fd5d0cd26ae55258bcd49748fc8a9206d2c178bafa'
ARCHIVE = 'sha256:4762c1a890f2a461406611408331cd1e103ed78332c72cc30e78f7d7dcef8080'
KEYS = ('reference', 'manifest_digest', 'config_digest', 'engine_image_id')


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def verify(path, expected):
    need(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 64*1024**2, 'invalid support archive')
    with zipfile.ZipFile(path) as z:
        members=z.infolist()
        need(len(members)<=128 and sum(m.file_size for m in members)<=128*1024**2, 'support bounds')
        names=[m.filename for m in members]
        need(len(names)==len(set(names)), 'duplicate member')
        for m in members:
            p=PurePosixPath(m.filename)
            need(not p.is_absolute() and str(p)==m.filename and '..' not in p.parts and '\\' not in m.filename and not m.is_dir() and not m.flag_bits&1 and stat.S_IFMT(m.external_attr>>16) in (0,stat.S_IFREG), 'unsafe member')
        raw=z.read('support-manifest.json')
        need(sha(raw)==expected, 'support manifest digest mismatch')
        sm=json.loads(raw); files=sm['files']
        need(sm['schema']=='aiops.oci.mixed-support.v4' and sm['production_authorized'] is False and sm['distribution_authorized'] is False and set(names)==set(files)|{'support-manifest.json'}, 'support scope or inventory mismatch')
        for n,h in files.items():
            need(sha(z.read(n))==h, 'file digest mismatch '+n)
        need(files['proof/inventory-proposal.json']==PROPOSAL and files['proof/provenance-index.json']==PROVENANCE and files['proof/producer-receipt.zip']==PRODUCER and files['proof/receiver-receipt.zip']==RECEIVER, 'foreign evidence')
        p=json.loads(z.read('proof/inventory-proposal.json')); ix=json.loads(z.read('proof/provenance-index.json'))
        b=json.loads(z.read('bundle/mixed-bom.json')); sb=json.loads(z.read('proof/sbom/index.json'))
        need(b['schema_version']==4 and b['classification']=='V3_FULL_ENTERPRISE_MIXED_BOM' and b['images']==p['images'] and b['inventory_proposal_sha256']==PROPOSAL and b['production_authorized'] is False and b['archive_sha256']==ARCHIVE, 'BOM mismatch')
        need(sb['schema_version']==4 and sb['classification']=='V3_FULL_ENTERPRISE_MIXED_SBOM' and sb['images']==ix['images'] and sb['bom_sha256']==files['bundle/mixed-bom.json'] and sb['provenance_index_sha256']==PROVENANCE and sb['production_authorized'] is False and sb['vulnerability_scan']=='NOT_RUN' and sb['scanner']==ix['scanner'], 'SBOM mismatch')
        need(len(b['images'])==24 and set(b['images'])==set(sb['images']), 'wrong role inventory')
        for role,row in sb['images'].items():
            need(all(row[k]==b['images'][role][k] for k in KEYS), 'image binding mismatch')
            need(files['proof/sbom/'+role+'.spdx.json']==row['report_sha256'], 'report binding mismatch')
        need(files['tools/verify_mixed_support.py']==sha(Path(__file__).read_bytes()), 'verifier identity mismatch')
        return dict(result='SUPPORT_BYTES_VERIFIED',support_manifest_sha256=expected,bom_sha256=files['bundle/mixed-bom.json'],sbom_index_sha256=files['proof/sbom/index.json'],support_verifier_sha256=files['tools/verify_mixed_support.py'],images=24,reports=24,packages=sum(r['packages'] for r in sb['images'].values()),files=len(files),signature_verified=False,distribution_authorized=False,production_authorized=False,runtime_qualified=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=Path); p.add_argument('--expected-support-sha',required=True)
    a=p.parse_args(); print(json.dumps(verify(a.archive,a.expected_support_sha),sort_keys=True))
