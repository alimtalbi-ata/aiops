"""Verify pinned real 23+1 LAB lineage; does not admit a distribution."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile

PINS = {
    'baseline': '7b86fe08f3ebe942aedd9038af8b3d3dd624278c268b1a91c6e2864a389426ee',
    'identity': '15d29d203ba27b9f53ef0325dc0785f0cd97a0c918aecd7dab661d2df4fa3e57',
    'scan': '0979daf022d3212d920e267d523081ecd73fc6fe27434fec23ad84031848761b',
    'proposal': 'bc98fa236c3effb71245e4063aa525d34ff1fb7ba5e56711cd996339879df3e7',
    'index': '08eda5f260e8ba248d79d149bef205f6b4d0568f7ac3efe3d95710b1c62a14a7',
    'statement': 'da9dce15e5c7348b294864683abb0c397f5325d02d79cc0affdb6b8fcbbe4491',
    'key': 'c0ff46cff295249a89d6cf8e8e5d844b174fbbc2589854a9c9509a6271a0b730',
}
BASE = 'b35854e1bca2193b76a65e4ad06cbcb92ab09750'
GAMMA = '17945a99a7ddc0156db3141740e4c6c69f295265'
SCAN = 'e9635eb4ff876081e636371f9c746045b5d34eb2'
IDENTITY = '4017414f4d39f2b36dbd874cceeff73aa62f45e4'
KEYS = ('reference', 'manifest_digest', 'config_digest', 'engine_image_id')


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def pinned(path, name):
    need(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 64*1024**2, 'unsafe input')
    raw = path.read_bytes()
    need(sha(raw) == 'sha256:' + PINS[name], 'foreign ' + name)
    return raw


def report(raw, row):
    doc = json.loads(raw)
    need(sha(raw) == row['report_sha256'], 'report digest mismatch')
    need(doc['SPDXID'] == 'SPDXRef-DOCUMENT' and doc['spdxVersion'] in ('SPDX-2.2','SPDX-2.3')
         and doc['dataLicense'] == 'CC0-1.0' and 'Tool: syft-1.38.0' in doc['creationInfo']['creators'], 'invalid SPDX')
    packages = doc['packages']
    ids = [p['SPDXID'] for p in packages]
    need(len(packages) == row['packages'] and len(ids) == len(set(ids)) and bool(ids)
         and all(p['name'] and p['SPDXID'].startswith('SPDXRef-') for p in packages), 'invalid packages')


def verify(baseline, identity, scan, proposal, index, combined):
    import io
    p = json.loads(pinned(proposal, 'proposal')); ix = json.loads(pinned(index, 'index'))
    with zipfile.ZipFile(io.BytesIO(pinned(baseline,'baseline'))) as b, \
         zipfile.ZipFile(io.BytesIO(pinned(identity,'identity'))) as i, \
         zipfile.ZipFile(io.BytesIO(pinned(scan,'scan'))) as s, \
         zipfile.ZipFile(combined) as c:
        for z in (b,i,s,c):
            need(len(z.namelist()) == len(set(z.namelist())) and z.testzip() is None, 'invalid ZIP')
        st=b.read('proof/auth/manifest.json'); key=b.read('proof/auth/public.der'); sig=b.read('proof/auth/manifest.sig')
        need(sha(st)=='sha256:'+PINS['statement'] and sha(key)=='sha256:'+PINS['key'] and len(key)==44 and len(sig)==64, 'foreign signature material')
        with tempfile.TemporaryDirectory() as t:
            r=Path(t)
            for n,v in [('statement',st),('key.der',key),('sig',sig)]: (r/n).write_bytes(v)
            subprocess.run(['openssl','pkeyutl','-verify','-pubin','-keyform','DER','-inkey',str(r/'key.der'),'-rawin','-in',str(r/'statement'),'-sigfile',str(r/'sig')],check=True,capture_output=True,timeout=15)
        st=json.loads(st); bom_raw=b.read('proof/image-bom.json'); old_raw=b.read('proof/sbom/index.json')
        need(st['source_sha']==BASE and st['production_authorized'] is False and sha(bom_raw)==st['bom_sha256'] and sha(old_raw)==st['sbom_index_sha256'], 'baseline binding mismatch')
        old=json.loads(bom_raw)['images']; old_ix=json.loads(old_raw); new=p['images']; rows=ix['images']
        need(len(old)==24 and set(old)==set(new)==set(rows) and [k for k in sorted(old) if old[k]!=new[k]]==['gamma'], 'not exact 23+1')
        need(ix['scanner']==old_ix['scanner'] and ix['proposal_sha256']=='sha256:'+PINS['proposal'], 'scanner/proposal mismatch')
        ri=json.loads(i.read('gamma-rootless-identity.json')); rs=json.loads(s.read('gamma-spdx-receipt.json')); rr=json.loads(s.read('gamma-rootless-identity.json'))
        for r,source in ((ri,IDENTITY),(rr,SCAN)):
            need(r['source_sha']==source and r['result']=='PASS' and r['rootless'] is True and r['engine_backend']=='containerd' and r['registry_roundtrip_verified'] is True and r['production_authorized'] is False and r['engine_image_id']==r['manifest_digest'], 'invalid identity receipt')
            need(all(r[k]==new['gamma'][k] for k in KEYS), 'foreign identity')
        need(rs['source_sha']==SCAN and rs['gamma_build_source']==GAMMA and rs['result']=='PASS' and rs['scanner']==ix['scanner'] and rs['production_authorized'] is False, 'invalid scan receipt')
        need(set(c.namelist())=={'provenance-index.json'}|{k+'.spdx.json' for k in rows}, 'combined ZIP inventory mismatch')
        need(c.read('provenance-index.json')==index.read_bytes(), 'combined index mismatch')
        for role,row in rows.items():
            source=rs if role=='gamma' else old_ix['images'][role]
            raw=s.read('gamma.spdx.json') if role=='gamma' else b.read('proof/sbom/'+role+'.spdx.json')
            need(all(row[k]==source[k]==new[role][k] for k in KEYS), 'image binding mismatch '+role)
            need(all(row[k]==source[k] for k in ('report_sha256','packages')), 'report binding mismatch '+role)
            need(row['image_source_sha']==(GAMMA if role=='gamma' else BASE) and row['inventory_source_sha']==(SCAN if role=='gamma' else BASE), 'source mismatch '+role)
            need(raw==c.read(role+'.spdx.json'), 'report bytes differ '+role)
            report(raw,row)
        total=sum(r['packages'] for r in rows.values())
        need(total==ix['packages'], 'package total mismatch')
    return dict(result='PINNED_EVIDENCE_VERIFIED',baseline_signature_verified=True,reused_roles=23,new_roles=1,reports=24,packages=total,full_content_verified=False,successor_signed=False,distribution_authorized=False,production_authorized=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('baseline','identity','scan','proposal','index','combined'): p.add_argument(name,type=Path)
    a=p.parse_args(); print(json.dumps(verify(**vars(a)),sort_keys=True))
