"""Prepare verified GAMMA-only flat OCI blobs, not a signed Enterprise release."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile
import zipfile

IMAGE_ZIP = 'd99ae3566a39d68234a65168039d6b109c75a58997c27881b1abf3b4771fe502'
RECEIPT_ZIP = 'e4e25be429dc4172467cee545446a4fef1b9286138f0afb030ff4466277068ba'
SOURCE = '17945a99a7ddc0156db3141740e4c6c69f295265'
MANIFEST = 'sha256:bbf0954653f0d098c8b65dcb685659594f1c7c8ddac4d78c4e37ca9c167b9749'
CONFIG = 'sha256:a860efeb67fd22685af11016eba626ca85f35084dd6b4da59d9ed7061affc914'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def pinned_zip(path, expected, member, limit):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit, 'unsafe ZIP')
    with path.open('rb') as f:
        need(hashlib.file_digest(f, 'sha256').hexdigest() == expected, 'foreign ZIP')
    with zipfile.ZipFile(path) as z:
        need(z.namelist() == [member] and z.getinfo(member).file_size <= limit, 'unexpected ZIP inventory')
        need(z.testzip() is None, 'ZIP CRC failure')
        return z.read(member)


def prepare(image, receipt, output):
    r = json.loads(pinned_zip(receipt, RECEIPT_ZIP, 'gamma-image-delta.json', 65536))
    need(r['source_sha'] == SOURCE and r['image_id'] == CONFIG and r['result'] == 'PASS'
         and r['production_authorized'] is False, 'foreign receipt')
    data = pinned_zip(image, IMAGE_ZIP, 'gamma-enterprise.docker.tar.gz', 64*1024**2)
    need(sha(data) == r['transport_sha256'] and len(data) == r['transport_bytes'], 'transport mismatch')
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as t:
        members = t.getmembers()
        need(len(members) <= 64 and len({m.name for m in members}) == len(members), 'unexpected TAR inventory')
        by_name = {m.name:m for m in members}
        def read(name, limit):
            m = by_name[name]
            need(m.isfile() and 0 < m.size <= limit, 'unsafe TAR member')
            return t.extractfile(m).read()
        def blob(d):
            key = d['digest']
            need(key.startswith('sha256:') and len(key)==71 and all(c in '0123456789abcdef' for c in key[7:]), 'invalid digest')
            raw = read('blobs/sha256/'+key[7:], 128*1024**2)
            need(len(raw)==d['size'] and sha(raw)==key, 'blob mismatch')
            return raw
        idx = json.loads(read('index.json', 65536))
        need(idx['schemaVersion']==2 and len(idx['manifests'])==1, 'unexpected index')
        md = idx['manifests'][0]
        need(md['digest']==MANIFEST and md['mediaType']=='application/vnd.oci.image.manifest.v1+json', 'foreign manifest')
        mr = blob(md); m = json.loads(mr)
        need(m['schemaVersion']==2 and m['mediaType']==md['mediaType'] and m['config']['digest']==CONFIG, 'foreign config')
        cr=blob(m['config']); c=json.loads(cr)
        need((c['os'],c['architecture'],c['config']['User'])==('linux','amd64','1000:1000'), 'unexpected image configuration')
        layers=m['layers']
        need(len(layers)==11 and all(x['mediaType']=='application/vnd.oci.image.layer.v1.tar' for x in layers), 'unexpected layers')
        need(c['rootfs']['diff_ids']==[x['digest'] for x in layers], 'DiffID mismatch')
        output.mkdir(mode=0o700)
        store=output/'blobs'; store.mkdir(mode=0o700)
        for d in [md,m['config'],*layers]:
            b=blob(d); p=store/d['digest'][7:]; p.write_bytes(b)
        graph = dict(schema='aiops.oci.gamma-flat-content.v1',source_sha=SOURCE,manifest_digest=MANIFEST,config_digest=CONFIG,
                     blobs={p.name:p.stat().st_size for p in sorted(store.iterdir())},layers=len(layers),
                     result='CONTENT_PREPARED',registry_engine_image_id=None,registry_roundtrip_verified=False,
                     successor_bom_created=False,distribution_authorized=False,production_authorized=False)
        (output/'gamma-content.json').write_text(json.dumps(graph,sort_keys=True,indent=2)+'\n')
        return graph


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('image',type=Path); p.add_argument('receipt',type=Path); p.add_argument('output',type=Path)
    a=p.parse_args(); print(json.dumps(prepare(a.image,a.receipt,a.output),sort_keys=True))
