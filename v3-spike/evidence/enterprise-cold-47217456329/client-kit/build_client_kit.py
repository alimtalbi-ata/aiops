#!/usr/bin/env python3
"""Package the frozen LAB installer tools, not OCI payloads or a customer qualification."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import stat
import zipfile

SOURCE = 'da6a2f48d9cfa4e5a9eb9a8b220f04cf1b1c4d0b'
SUPPORT = '0d01599e1cb98e9f9317eb8ca6809c7568d09de8'
PREFIX = Path('v3-spike/evidence/enterprise-cold-47217456329')
PINS = {
    'host-preflight/enterprise_host_preflight.py':'dedf17d60e96f11ed30e156fcbb450c4da888060',
    'host-preflight/enterprise_install_lease.py':'496ae853cf3d022061ca679b3d429cc37216139d',
    'host-preflight/enterprise_daemon_guard.py':'b5904187c3d04e9fcf261a89bc8a0f6fcf392c57',
    'restore-inputs/enterprise_restore_inputs.py':'bfb83787f7c10579cf67bf7862376fd623134fd3',
    'restore-inputs/enterprise_registry_restore.py':'ab8c4bd19d71e71b84f2adc5b734f4d5b7ed9ee4',
    'restore-inputs/enterprise_cold_pull.py':'5cdd635be09e50dfc11bab70a5a3fa2a51a44970',
    'restore-inputs/enterprise_base_start.py':'8126b0e00d781e45b061c4a772ba744850302cca',
    'restore-inputs/enterprise_functional_smoke.py':'f42e1c5b68ffa3e35a5fded1982c6ff79a6e2bc0',
    'restore-inputs/enterprise_capacity_start.py':'c0d1f2d441e23742e901bcc1d09ab7cc1d840c65',
    'demo-handoff/enterprise_demo_handoff.py':'78e59c6ba7fee3d9131bb50df6b473b6cd8d0a28',
    'demo-handoff/enterprise_demo_runtime.py':'7979b4b1f7d1060c3de515291f095b113988f65c',
    'demo-handoff/enterprise_demo_start.py':'c77057d887fa54e9a76282e049ab2e5c56100e58',
    'retained-recovery/recover_originals.py':'1978bafed12acf8e42b93af81f66ca10df6f30b6',
}
INPUTS = {
    'github-actions-artifact-15780199687.zip':'3ec6721cedec4c53b4733419acbc750f4737a0ca64a0d6583e930a12b0ad96df',
    'github-actions-artifact-15780556061.zip':'ad2cc641b4b4c70430ea7d2172823436bfd00b7b5106340165b04fc2414ddddf',
    'github-actions-artifact-15781106658.zip':'3d55c3d635fd227fe5f9b96a84394f6f74aa49753e872422cfc11ebd7af134bc',
}
README = '''# AIOPS V3 Enterprise — LAB installer tools (candidate)

This ZIP contains tools only: no OCI images, models, credentials, or running platform.
Product source da6a2f48; frozen support 0d01599e. LAB only, production DENY, L4 HOLD.
Parent runtime 8f327283 passed retained LAB STATUS/STOP/START in run 47328909081.
This kit adds receipt pre-action checks tested with doubles in run 47331823772;
no actual lifecycle qualification of this exact support revision is claimed.

Prerequisites: dedicated Linux amd64 nonroot rootless Docker daemon, private canonical
root named aiops-v3-enterprise-lab, cgroup v2 with systemd delegation, Compose,
Python 3.11+, OpenSSL, network for pinned registry/models; capacity also requires
Playwright 1.51.0 and Chromium in root/browser-venv and root/chromium. Host
provisioning is not supplied or qualified here. Do not use a shared or production daemon.

1. Verify this ZIP against the independently published SHA256 and frozen build contract.
2. Obtain the exact three original ZIPs listed in manifest.json, or recover from the
   exact retention artifact 15782400163 (expires 2027-01-02) with recover_originals.py.
3. Run enterprise_host_preflight.py ROOT on the empty dedicated daemon. A PASS is
   read-only, not an authorization. Verify inputs with enterprise_restore_inputs.py
   SUPPORT_ZIP PROOF_ZIP --payload PAYLOAD_ZIP before mutation.
4. The qualified nonpersistent LAB recipe uses enterprise_registry_restore.py ROOT
   SUPPORT_ZIP PROOF_ZIP PAYLOAD_ZIP --pull-product-images --start-base
   --qualify-functional --qualify-capacity. Run only on a disposable dedicated LAB;
   its temporary services are removed on completion. Models are fetched separately.
5. The optional --retain-demo and enterprise_demo_runtime.py ROOT status|stop|start
   are candidate features, not approved for client use until their real qualification.
   Never upload private state, environment files, secret hashes or Docker configuration.

No new actions or production access are authorized. Do not treat this kit as a
standalone offline installer, a durable customer deployment, or a signed product release.
'''


def require(ok, message):
    if not ok:
        raise ValueError(message)


def blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def manifest(files, pins):
    return {'classification':'ENTERPRISE_LAB_TOOLS_PACKAGE_ONLY','source_sha':SOURCE,
            'support_sha':SUPPORT,'production_authorized':False,'runtime_qualified':False,
            'persistent_lifecycle_qualified':False,'l4_ready':False,'oci_payload_included':False,
            'required_input_zip_sha256':INPUTS,
            'files':{name:{'sha256':sha(raw),'bytes':len(raw),'git_blob':pins.get(name)} for name,raw in sorted(files.items())}}


def build(root, pins=PINS):
    root=root.resolve(strict=True)
    files={}; selected={}
    for relative, expected in sorted(pins.items()):
        path=root/PREFIX/relative
        require(path.resolve(strict=True)==path and path.is_file() and not path.is_symlink(),'unsafe source file')
        require(path.stat().st_size<=128*1024,'source too large')
        raw=path.read_bytes(); name=path.name
        require(name.endswith('.py') and name not in files and blob(raw)==expected,'source identity mismatch')
        files[name]=raw;selected[name]=expected
    files['README.md']=README.encode()
    files['manifest.json']=(json.dumps(manifest(files,selected),sort_keys=True,indent=2)+'\n').encode()
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,raw in sorted(files.items()):
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.create_system=3;info.external_attr=(stat.S_IFREG|0o644)<<16
            info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,raw,compresslevel=9)
    return out.getvalue()


def verify(raw,pins=PINS):
    selected={Path(k).name:v for k,v in pins.items()}
    require(len(selected)==len(pins) and len(raw)<=2*1024*1024,'invalid kit bounds')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        rows=z.infolist();names=set(selected)|{'README.md','manifest.json'}
        require(len(rows)==len(names) and set(z.namelist())==names,'kit inventory mismatch')
        for row in rows:
            require(not row.is_dir() and stat.S_IFMT(row.external_attr>>16)==stat.S_IFREG and row.file_size<=128*1024,'unsafe kit member')
        files={name:z.read(name) for name in names-{'manifest.json'}}
        require(files['README.md']==README.encode(),'guide mismatch')
        for name,expected in selected.items():require(blob(files[name])==expected,'kit source mismatch')
        m=json.loads(z.read('manifest.json'))
        require(m==manifest(files,selected),'kit manifest mismatch')
    return {'result':'PASS_TOOLS_PACKAGE_ONLY','files':len(files),'sha256':sha(raw),'size_bytes':len(raw),
            'source_sha':SOURCE,'support_sha':SUPPORT,'production_authorized':False,'runtime_qualified':False,'l4_ready':False}


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='operation',required=True)
    b=sub.add_parser('build');b.add_argument('checkout',type=Path);b.add_argument('output',type=Path)
    v=sub.add_parser('verify');v.add_argument('archive',type=Path)
    a=p.parse_args()
    if a.operation=='build':
        raw=build(a.checkout);result=verify(raw)
        with a.output.open('xb') as f:f.write(raw)
    else:
        require(a.archive.is_file() and not a.archive.is_symlink() and a.archive.stat().st_size<=2*1024*1024,'invalid kit archive')
        result=verify(a.archive.read_bytes())
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':main()
