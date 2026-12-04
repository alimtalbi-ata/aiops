"""Assemble exact frozen LAB inputs; not a runtime qualification or signature."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import stat
import tempfile
import zipfile

SOURCE='da6a2f48d9cfa4e5a9eb9a8b220f04cf1b1c4d0b'
SUPPORT='0d01599e1cb98e9f9317eb8ca6809c7568d09de8'
PINS={
    'enterprise-lab-tools-0d01599e.zip':(38277,'f89d9c3fe52a9af4b72536d77e48cffd11f88351d6ada21b1a48b137582ee157'),
    'github-actions-artifact-15780199687.zip':(1516011678,'3ec6721cedec4c53b4733419acbc750f4737a0ca64a0d6583e930a12b0ad96df'),
    'github-actions-artifact-15780556061.zip':(112493,'ad2cc641b4b4c70430ea7d2172823436bfd00b7b5106340165b04fc2414ddddf'),
    'github-actions-artifact-15781106658.zip':(5016329,'3d55c3d635fd227fe5f9b96a84394f6f74aa49753e872422cfc11ebd7af134bc'),
}


def require(ok,message):
    if not ok: raise ValueError(message)


def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def manifest(pins):
    return {'classification':'ENTERPRISE_LAB_DISTRIBUTION_BYTES_ONLY','source_sha':SOURCE,'support_sha':SUPPORT,
            'files':{name:{'bytes':size,'sha256':digest} for name,(size,digest) in pins.items()},
            'production_authorized':False,'runtime_qualified':False,'persistent_lifecycle_qualified':False,
            'models_included':False,'host_provisioning_included':False,'l4_ready':False}


def entry(name):
    i=zipfile.ZipInfo(name,(1980,1,1,0,0,0));i.create_system=3;i.external_attr=(stat.S_IFREG|0o644)<<16
    i.compress_type=zipfile.ZIP_STORED
    return i


def verify(path,pins=PINS):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<=sum(s for s,_ in pins.values())+65536,'archive bounds')
    before=sha(path)
    with zipfile.ZipFile(path) as z:
        names=set(pins)|{'distribution-manifest.json'};rows=z.infolist()
        require(len(rows)==len(names) and set(z.namelist())==names,'distribution inventory')
        for row in rows:
            require(not row.is_dir() and stat.S_IFMT(row.external_attr>>16)==stat.S_IFREG and row.compress_type==zipfile.ZIP_STORED,'unsafe member')
        require(z.getinfo('distribution-manifest.json').file_size<=16384,'manifest bounds')
        require(json.loads(z.read('distribution-manifest.json'))==manifest(pins),'manifest mismatch')
        for name,(size,digest) in pins.items():
            require(z.getinfo(name).file_size==size,'member size mismatch')
            with z.open(name) as f: actual=hashlib.file_digest(f,'sha256').hexdigest()
            require(actual==digest,'member digest mismatch')
    require(sha(path)==before,'distribution changed')
    return {'result':'PASS_DISTRIBUTION_BYTES_ONLY','source_sha':SOURCE,'support_sha':SUPPORT,'files':len(pins),'bytes':path.stat().st_size,'sha256':before,'runtime_qualified':False,'production_authorized':False,'l4_ready':False}


def build(inputs,output,pins=PINS):
    require(not output.exists() and not output.is_symlink(),'output already exists')
    for name,(size,digest) in pins.items():
        p=inputs/name
        require(p.is_file() and not p.is_symlink() and p.stat().st_size==size and sha(p)==digest,'input trust mismatch')
    with tempfile.TemporaryDirectory(dir=output.parent,prefix='.delivery-') as tmp:
        candidate=Path(tmp)/'distribution.zip'
        with zipfile.ZipFile(candidate,'x',allowZip64=True) as z:
            for name in sorted(pins):
                with (inputs/name).open('rb') as src,z.open(entry(name),'w',force_zip64=True) as dest:
                    shutil.copyfileobj(src,dest,1024*1024)
            z.writestr(entry('distribution-manifest.json'),json.dumps(manifest(pins),sort_keys=True,indent=2)+'\n')
        receipt=verify(candidate,pins)
        # Atomic no-overwrite publication on the same filesystem.
        import os
        os.link(candidate,output)
        return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='operation',required=True)
    b=sub.add_parser('build');b.add_argument('inputs',type=Path);b.add_argument('output',type=Path)
    v=sub.add_parser('verify');v.add_argument('archive',type=Path)
    a=p.parse_args();print(json.dumps(build(a.inputs,a.output) if a.operation=='build' else verify(a.archive),sort_keys=True))


if __name__=='__main__':main()
