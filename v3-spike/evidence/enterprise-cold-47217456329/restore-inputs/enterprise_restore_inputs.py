#!/usr/bin/env python3
"""Verify exact Enterprise restore inputs before any Docker or registry mutation."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

SOURCE = 'da6a2f48d9cfa4e5a9eb9a8b220f04cf1b1c4d0b'
TRUST = {
    'support_zip': 'ad2cc641b4b4c70430ea7d2172823436bfd00b7b5106340165b04fc2414ddddf',
    'proof_zip': '3d55c3d635fd227fe5f9b96a84394f6f74aa49753e872422cfc11ebd7af134bc',
    'payload_zip': '3ec6721cedec4c53b4733419acbc750f4737a0ca64a0d6583e930a12b0ad96df',
    'bom': '6e43e7e5c26991d6f4ebdb13340b57214a4b953aca1a46d7dfbcb497817ac21a',
    'archive': 'bd3a943b3d41a36198963eaad4e832fe7d520a9e87e7d99d4d5970026a8c2e98',
    'support_manifest': '526c5f2637b4d2dec8cbc0e44a28c75c651105ca617c23722aae5d78e7c85e3b',
    'support_verifier': '4e8ee26f19d74a795f1748463b7b8495105f320f12da6e66444c06c2df28fd23',
    'key': '5bf9e91d1f5137d1dcb566443ab1b4efdb768c9b292efa7a3ac9e53bc2375c40',
    'sbom': '35c9aae518bb727cfd0b504abe76ddadf75a905da36a1d22f5e750e65e51057c',
    'registry': 'docker.io/library/registry@sha256:a3d8aaa63ed8681a604f1dea0aa03f100d5895b6a58ace528858a7b332415373',
    'producer': '3372bc9d-af6a-4445-abd2-0edb21241b15',
}
ROLES = set('postgres core twin evidence policy temporal-postgres temporal worker gamma e17-target capacity-client enterprise-owner enterprise-browser'.split())

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def pref(key):
    return 'sha256:' + TRUST[key]

def extract(path, destination, expected, limit, exact=None):
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= limit, 'invalid ZIP')
    require(sha(path) == expected, 'ZIP trust digest mismatch')
    destination.mkdir(mode=0o700)
    with zipfile.ZipFile(path) as z:
        rows = z.infolist()
        require(0 < len(rows) <= 128 and len({r.filename for r in rows}) == len(rows), 'ZIP inventory')
        if exact is not None:
            require({r.filename for r in rows} == exact, 'unexpected ZIP members')
        require(sum(r.file_size for r in rows) <= limit, 'ZIP expanded size')
        for row in rows:
            name = PurePosixPath(row.filename)
            mode = (row.external_attr >> 16) & 0xffff
            require(not name.is_absolute() and name.as_posix() == row.filename and '..' not in name.parts
                    and not row.is_dir() and not stat.S_ISLNK(mode) and stat.S_IFMT(mode) in (0, stat.S_IFREG), 'unsafe ZIP member')
            target = destination / name
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with z.open(row) as source, target.open('xb') as out:
                while chunk := source.read(1024**2):
                    out.write(chunk)
    require(sha(path) == expected, 'ZIP changed during extraction')

@contextmanager
def verified_inputs(support_zip, proof_zip, payload_zip=None):
    # All temporary files are private; no code from archives executes before the bootstrap hash check.
    with tempfile.TemporaryDirectory(prefix='enterprise-restore-') as tmp:
        root = Path(tmp)
        support, proof = root/'support', root/'proof'
        extract(support_zip, support, TRUST['support_zip'], 32*1024**2)
        extract(proof_zip, proof, TRUST['proof_zip'], 128*1024**2)
        release = support/'v3-spike/kit/release-lab'
        require(sha(release/'runtime_payload.py') == TRUST['support_verifier'], 'bootstrap verifier mismatch')
        require(sha(support/'runtime-manifest.json') == TRUST['support_manifest'], 'support manifest mismatch')
        env = {'PATH':'/usr/bin:/bin:/usr/local/bin','HOME':str(root),'LANG':'C','LC_ALL':'C'}
        def call(script, *args):
            cmd = [sys.executable,'-E','-s','-B',str(release/script),*map(str,args)]
            return json.loads(subprocess.check_output(cmd, cwd=release, env=env, stderr=subprocess.PIPE, timeout=600))
        sup = call('runtime_payload.py','verify',support,pref('support_manifest'),SOURCE)
        require(sup['result']=='PASS' and sup['files']==42 and sup['production_authorized'] is False, 'support verification failed')
        sig = call('distribution_manifest.py','verify',proof/'auth/manifest.json',proof/'auth/manifest.sig',proof/'auth/public.der',pref('key'),SOURCE,TRUST['producer'])
        doc = sig['statement']
        require(sig['result']=='PASS' and doc['production_authorized'] is False and doc['schema_version']==3, 'signature scope')
        for field,key in [('bom_sha256','bom'),('archive_sha256','archive'),('support_manifest_sha256','support_manifest'),('support_verifier_sha256','support_verifier'),('sbom_index_sha256','sbom')]:
            require(doc[field]==pref(key), 'signed trust mismatch: '+field)
        require(doc['registry_reference']==TRUST['registry'], 'registry mismatch')
        require(sha(proof/'image-bom.json')==TRUST['bom'] and sha(proof/'sbom/index.json')==TRUST['sbom'], 'BOM/SBOM mismatch')
        bom=json.loads((proof/'image-bom.json').read_bytes())
        require(bom['source_sha']==SOURCE and bom['classification']=='DISPOSABLE_POC_ENTERPRISE_IMAGE_BOM' and set(bom['images'])==ROLES and bom['production_authorized'] is False, 'BOM scope')
        sbom=call('sbom_contract.py','verify',proof/'image-bom.json',proof/'sbom')
        require(sbom['result']=='PASS' and set(sbom['images'])==ROLES and sbom['vulnerability_scan']=='NOT_RUN','SBOM scope')
        blobs=None
        if payload_zip is not None:
            extract(payload_zip,root/'payload',TRUST['payload_zip'],3*1024**3,{'enterprise-content.tar'})
            archive=root/'payload/enterprise-content.tar'
            require(sha(archive)==TRUST['archive'],'archive mismatch')
            unpack=call('oci_envelope.py','unpack',archive,root/'content',pref('archive'),pref('bom'))
            content=call('oci_transport.py','verify',root/'content',pref('bom'))
            require((root/'content/image-bom.json').read_bytes()==(proof/'image-bom.json').read_bytes(), 'payload BOM mismatch')
            for receipt in (unpack,content):
                require(receipt['result']=='PASS' and receipt['source_sha']==SOURCE and receipt['production_authorized'] is False,'payload verification scope')
            blobs=content
        require(call('runtime_payload.py','verify',support,pref('support_manifest'),SOURCE)==sup,'support changed')
        report = {'classification':'ENTERPRISE_RESTORE_INPUT_VERIFICATION_ONLY','source_sha':SOURCE,'result':'PASS_FULL_PAYLOAD_INPUTS' if blobs else 'PASS_METADATA_ONLY', 'images':len(ROLES),'support_files':sup['files'],'spdx_package_entries':sum(x['packages'] for x in sbom['images'].values()),'payload_verified':blobs is not None,'content_receipt':blobs,'registry_written':False,'docker_executed':False,'installation_performed':False,'runtime_qualified':False,'production_authorized':False,'l4_ready':False,'signature_scope':'EPHEMERAL_LAB','vulnerability_scan':'NOT_RUN'}

        yield root, report
        require(call('runtime_payload.py','verify',support,pref('support_manifest'),SOURCE)==sup,'support changed after use')

def verify(support_zip, proof_zip, payload_zip=None):
    with verified_inputs(support_zip, proof_zip, payload_zip) as (_, report):
        return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('support',type=Path); parser.add_argument('proof',type=Path)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--payload',type=Path); mode.add_argument('--metadata-only',action='store_true')
    args=parser.parse_args()
    print(json.dumps(verify(args.support,args.proof,args.payload),sort_keys=True,indent=2))

if __name__=='__main__': main()
