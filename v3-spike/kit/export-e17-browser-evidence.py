"""Export only the two known synthetic browser screenshot bundles; no audit DB."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import struct
import zipfile

STAGES = ("01-catalogue","02-context-evidence","03-timeline","04-policy",
          "05-hitl-request","06-hitl-approved","07-worker-submitted","08-verify-audit")

VIEWPORTS=((1440,1000),(1920,1080))
ANCHORS=('#queue-view','#overview-content','#enterprise-timeline','#overview-policy',
         '#e17-operator-panel','#e17-operator-panel','#e17-operator-panel','#e17-state')

def export_desktop(bundle,directory,prefix,source_sha,panel):
    directory=directory/'desktop'
    if not directory.exists():
        if panel['result']=='PASS':raise ValueError('missing desktop evidence')
        return
    if directory.resolve()!=directory:raise ValueError('unsafe desktop directory')
    path=directory/'manifest.json'
    if not path.is_file() or path.is_symlink():raise ValueError('invalid desktop manifest')
    raw=path.read_bytes()
    if len(raw)>65536:raise ValueError('oversized desktop manifest')
    data=json.loads(raw)
    if (data['source_sha']!=source_sha or data['classification']!='REAL_CHROMIUM_TO_PRODUCT_WORKER_DESKTOP_VIEWPORT'
            or data['production_authorized'] is not False or data['result'] not in ('INCOMPLETE','PASS')
            or not re.fullmatch(r'RUN-[A-F0-9]{16}',data['run_id'])):
        raise ValueError('invalid desktop provenance')
    panels=panel['captures']
    entries=data['captures']
    if len(entries)>2*len(panels) or (panel['result']=='PASS' and (data['result']!='PASS' or len(entries)!=16)) or (data['result']=='PASS' and len(entries)!=16):
        raise ValueError('invalid desktop completeness')
    for index,item in enumerate(entries):
        stage_index,viewport_index=divmod(index,2)
        stage=STAGES[stage_index]
        w,h=VIEWPORTS[viewport_index]
        name=f'{stage}-{w}x{h}.png'
        base=panels[stage_index]
        if (item['file']!=name or item['stage']!=stage or item['viewport']!=dict(width=w,height=h)
                or item['anchor']!=ANCHORS[stage_index] or item['selector']!=base['selector']
                or item['run_id']!=base['run_id'] or item['verdict']!=base['verdict']
                or (stage_index>0 and item['run_id']!=data['run_id'])):
            raise ValueError('desktop/panel identity mismatch')
        file=directory/name
        if not file.is_file() or file.is_symlink():raise ValueError('invalid desktop screenshot')
        blob=file.read_bytes()
        if (not 1024<len(blob)<=20_000_000 or blob[:16]!=b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
                or struct.unpack('>II',blob[16:24])!=(w,h) or len(blob)!=item['bytes']
                or hashlib.sha256(blob).hexdigest()!=item['sha256']):
            raise ValueError('invalid desktop digest or dimensions')
        bundle.writestr(prefix+'desktop/'+name,blob)
    bundle.writestr(prefix+'desktop/manifest.json',raw)

def export(source_sha, output):
    if not re.fullmatch(r"[a-f0-9]{40}",source_sha) or os.getuid()!=1000:
        raise ValueError("exact disposable source and uid required")
    root=Path("/audit")
    assert root.resolve()==root and root.stat().st_uid==os.getuid()
    with zipfile.ZipFile(output,"w",compression=zipfile.ZIP_DEFLATED) as bundle:
        for index in range(2):
            directory=root/"linked-campaign"/("episode-%d"%index)/"browser-evidence"
            if not directory.exists():continue
            if directory.resolve()!=directory:raise ValueError("unsafe screenshot directory")
            manifest=directory/"manifest.json"
            if not manifest.is_file() or manifest.is_symlink():raise ValueError("invalid manifest")
            raw=manifest.read_bytes()
            if len(raw)>65536:raise ValueError("oversized manifest")
            data=json.loads(raw)
            if (data["source_sha"]!=source_sha or data["classification"]!="REAL_CHROMIUM_TO_PRODUCT_WORKER"
                    or data["production_authorized"] is not False or data["result"] not in ("INCOMPLETE","PASS")):
                raise ValueError("unexpected capture provenance")
            entries=data["captures"]
            names=[item["file"] for item in entries]
            if names!=[stage+".png" for stage in STAGES[:len(names)]] or len(names)>len(STAGES):
                raise ValueError("invalid capture sequence")
            if data["result"]=="PASS" and len(names)!=len(STAGES):raise ValueError("incomplete PASS")
            prefix="episode-%d/"%index
            for item in entries:
                file=directory/item["file"]
                if not file.is_file() or file.is_symlink():raise ValueError("invalid screenshot")
                blob=file.read_bytes()
                if (not blob.startswith(b"\x89PNG\r\n\x1a\n") or len(blob)!=item["bytes"]
                        or not 1024<len(blob)<=20_000_000 or hashlib.sha256(blob).hexdigest()!=item["sha256"]):
                    raise ValueError("invalid screenshot digest")
                bundle.writestr(prefix+item["file"],blob)
            bundle.writestr(prefix+"manifest.json",raw)
            export_desktop(bundle,directory,prefix,source_sha,data)

if __name__=="__main__":
    export(sys.argv[1],sys.stdout.buffer)
