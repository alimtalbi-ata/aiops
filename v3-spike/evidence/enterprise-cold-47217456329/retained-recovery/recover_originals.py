#!/usr/bin/env python3
"""Recover exact original OCI input ZIPs from the independently retained archive."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import stat
import tempfile
import zipfile

SOURCE = 'da6a2f48d9cfa4e5a9eb9a8b220f04cf1b1c4d0b'
PRESERVATION_SHA = '85a9e2133a83addacec0eedf0a2bee9b91e08113'
OUTER_SIZE = 1521142906
OUTER_SHA = '6c994bdf3bf07fa0c42059385a2b1f95d0ada0f5f6f76c1a610182c0879e5f4a'
ORIGINALS = (
    (15780199687,'v3-enterprise-content-payload',1516011678,'3ec6721cedec4c53b4733419acbc750f4737a0ca64a0d6583e930a12b0ad96df'),
    (15780556061,'v3-e17-runtime-support',112493,'ad2cc641b4b4c70430ea7d2172823436bfd00b7b5106340165b04fc2414ddddf'),
    (15781106658,'v3-enterprise-signed-distribution',5016329,'3d55c3d635fd227fe5f9b96a84394f6f74aa49753e872422cfc11ebd7af134bc'),
)


def require(ok,message):
    if not ok: raise ValueError(message)


def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def recover(archive,dest,outer_size=OUTER_SIZE,outer_sha=OUTER_SHA,originals=ORIGINALS):
    require(archive.is_file() and not archive.is_symlink() and archive.stat().st_size==outer_size and sha(archive)==outer_sha,'preservation ZIP trust mismatch')
    require(not dest.exists() and not dest.is_symlink() and dest.parent.is_dir(),'new destination required')
    expected={f'{i}-{name}.zip':(i,name,size,digest) for i,name,size,digest in originals}
    with tempfile.TemporaryDirectory(prefix='.recover-',dir=dest.parent) as tmp:
        stage=Path(tmp)/'originals';stage.mkdir(mode=0o700)
        with zipfile.ZipFile(archive) as z:
            entries=z.infolist()
            require(len(entries)==len(expected)+1 and {e.filename for e in entries}==set(expected)|{'retention-report.json'},'preservation inventory mismatch')
            for e in entries:
                mode=e.external_attr>>16
                require(not e.is_dir() and stat.S_IFMT(mode) in (0,stat.S_IFREG),'unsafe preservation member')
            require(0<z.getinfo('retention-report.json').file_size<=65536,'report size')
            report=json.loads(z.read('retention-report.json'))
            require(report['classification']=='ORIGINAL_ENTERPRISE_CI_EVIDENCE_RETENTION_ONLY' and report['result']=='PASS_ORIGINAL_BYTES_VERIFIED' and report['source_run']==47217456329 and report['source_sha']==SOURCE and report['source_producer_job']==144650606778 and str(report['preservation_run'])=='47219789084' and report['preservation_sha']==PRESERVATION_SHA and report['production_authorized'] is False and report['qualification_transferred'] is False,'retention identity mismatch')
            rows=report['archives']
            require(len(rows)==len(expected) and {r['file'] for r in rows}==set(expected),'retention report inventory mismatch')
            recovered=[]
            for row in rows:
                name=row['file']; ident,label,size,digest=expected[name]
                require(row['artifact_id']==ident and row['name']==label and row['size_bytes']==size and row['sha256']==digest and row['crc_ok'] is True,'retained row mismatch')
                require(z.getinfo(name).file_size==size,'inner ZIP size mismatch')
                target=stage/f'github-actions-artifact-{ident}.zip'
                with z.open(name) as source,target.open('xb') as out:
                    shutil.copyfileobj(source,out,1024*1024)
                require(target.stat().st_size==size and sha(target)==digest,'inner ZIP trust mismatch')
                with zipfile.ZipFile(target) as inner:
                    names=inner.namelist()
                    require(len(names)==len(set(names)) and len(names)==row['members'] and inner.testzip() is None,'inner ZIP integrity mismatch')
                recovered.append({'artifact_id':ident,'file':target.name,'size_bytes':size,'sha256':digest,'members':len(names)})
        require(sha(archive)==outer_sha,'preservation ZIP changed during recovery')
        result={'classification':'ENTERPRISE_ORIGINAL_INPUT_RECOVERY_ONLY','result':'PASS_ORIGINAL_BYTES_RECOVERED','source_sha':SOURCE,'source_run':47217456329,'preservation_artifact':15782400163,'preservation_sha256':outer_sha,'archives':sorted(recovered,key=lambda x:x['artifact_id']),'production_authorized':False,'runtime_qualified':False,'qualification_transferred':False}
        (stage/'recovery-receipt.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
        require(not dest.exists() and not dest.is_symlink(),'destination appeared during recovery')
        stage.rename(dest)
        return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('archive',type=Path);p.add_argument('destination',type=Path)
    a=p.parse_args();print(json.dumps(recover(a.archive,a.destination),sort_keys=True))


if __name__=='__main__': main()
