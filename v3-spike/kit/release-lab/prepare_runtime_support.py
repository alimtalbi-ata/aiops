"""Prepare unsigned runtime support for the pinned mixed OCI candidate."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

SUPPORT = 'sha256:7b86fe08f3ebe942aedd9038af8b3d3dd624278c268b1a91c6e2864a389426ee'
STATEMENT = 'sha256:da9dce15e5c7348b294864683abb0c397f5325d02d79cc0affdb6b8fcbbe4491'
KEY = 'sha256:c0ff46cff295249a89d6cf8e8e5d844b174fbbc2589854a9c9509a6271a0b730'
PROPOSAL = 'sha256:bc98fa236c3effb71245e4063aa525d34ff1fb7ba5e56711cd996339879df3e7'
COMPOSE = ('compose.yml','compose.consoles.yml','compose.n8n.yml','compose.glpi.yml','compose.mattermost.yml')
REF = re.compile(rb'127\.0\.0\.1:15080/aiops-v3/([a-z0-9-]+)@sha256:[a-f0-9]{64}')


def need(ok, reason):
    if not ok: raise ValueError(reason)


def sha(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def prepare(support, proposal, output):
    sr = support.read_bytes(); pr = proposal.read_bytes()
    need(sha(sr)==SUPPORT and sha(pr)==PROPOSAL,'foreign pinned input')
    p=json.loads(pr)
    with zipfile.ZipFile(support) as z:
        need(len(z.namelist())==len(set(z.namelist())) and z.testzip() is None,'invalid support ZIP')
        st=z.read('proof/auth/manifest.json'); key=z.read('proof/auth/public.der'); sig=z.read('proof/auth/manifest.sig')
        need(sha(st)==STATEMENT and sha(key)==KEY and len(sig)==64,'foreign authentication material')
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for n,b in [('statement',st),('public.der',key),('sig',sig)]: (root/n).write_bytes(b)
            subprocess.run(['openssl','pkeyutl','-verify','-pubin','-keyform','DER','-inkey',str(root/'public.der'),'-rawin','-in',str(root/'statement'),'-sigfile',str(root/'sig')],check=True,capture_output=True,timeout=15)
        st=json.loads(st); bm=z.read('bundle/full-enterprise-bom.json'); sm=z.read('bundle/console-distribution-manifest.json')
        need(sha(bm)==st['bom_sha256']==p['baseline_bom_sha256'] and sha(sm)==st['support_manifest_sha256'],'baseline support mismatch')
        old=json.loads(bm)['images']; new=p['images']; files=json.loads(sm)['files']
        need(set(old)==set(new) and len(old)==24 and [r for r in sorted(old) if old[r]!=new[r]]==['gamma'],'not exact delta')
        need({'bundle/'+n for n in files}|{'bundle/console-distribution-manifest.json'}=={n for n in z.namelist() if n.startswith('bundle/') and not n.endswith('/')},'support inventory mismatch')
        for n,h in files.items(): need(sha(z.read('bundle/'+n))=='sha256:'+h,'support hash mismatch '+n)
        selected=sorted(n for n in files if n in COMPOSE or n.startswith(('sql/','multiconsole/','observability/')) or n=='n8n-incident-to-run.json')
        need(set(COMPOSE)<=set(selected),'missing compose')
        changed={}; rows={}; out={}; roles=[]
        for n in selected:
            original=z.read('bundle/'+n); data=original
            if n in COMPOSE:
                for match in REF.finditer(original):
                    role=match.group(1).decode(); need(role in old and match.group().decode()==old[role]['reference'],'foreign compose reference')
                    roles.append(role)
                if n=='compose.yml':
                    a=old['gamma']['reference'].encode(); b=new['gamma']['reference'].encode()
                    need(original.count(a)==1,'gamma substitution is not unique')
                    data=original.replace(a,b)
                for match in REF.finditer(data):
                    role=match.group(1).decode(); need(match.group().decode()==new[role]['reference'],'candidate compose mismatch')
            if data!=original: changed[n]={'original_sha256':sha(original),'candidate_sha256':sha(data)}
            out[n]=data; rows[n]=sha(data)
        need(set(changed)=={'compose.yml'} and len(roles)==len(set(roles))==20 and set(roles)==set(old)-{'capacity-client','e17-target','enterprise-browser','enterprise-owner'},'unexpected runtime declarations')
    doc=dict(schema='aiops.oci.mixed-runtime-support-preview.v1',baseline_support_manifest_sha256=st['support_manifest_sha256'],baseline_statement_sha256=STATEMENT,inventory_proposal_sha256=PROPOSAL,files=rows,changed=changed,compose_roles=sorted(roles),baseline_signature_verified=True,original_support_files_verified=len(files),runtime_config_only=True,compose_semantics_qualified=False,successor_signed=False,distribution_authorized=False,production_authorized=False)
    out['runtime-support-preview.json']=(json.dumps(doc,sort_keys=True,indent=2)+'\n').encode()
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for n,data in sorted(out.items()):
            i=zipfile.ZipInfo(n,date_time=(1980,1,1,0,0,0)); i.compress_type=zipfile.ZIP_DEFLATED; i.external_attr=0o600<<16; z.writestr(i,data)
    with zipfile.ZipFile(output) as z:
        need(z.testzip() is None and set(z.namelist())==set(out) and all(z.read(n)==b for n,b in out.items()),'readback mismatch')
    return dict(result='RUNTIME_SUPPORT_PREVIEW_VERIFIED',files=len(rows),changed_files=len(changed),compose_roles=len(roles),zip_sha256=sha(output.read_bytes()),distribution_authorized=False,production_authorized=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('support','proposal','output'): p.add_argument(n,type=Path)
    print(json.dumps(prepare(**vars(p.parse_args())),sort_keys=True))
