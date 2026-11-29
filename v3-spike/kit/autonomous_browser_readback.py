"""Actual Chromium readback of a completed autonomous episode, not action replay."""
import hashlib
import json
import re
import struct
from pathlib import Path

STAGES=(("01-catalogue","#queue-view"),("02-context","#overview-content"),
        ("03-autonomous-progress","#overview-autonomy-cards"),
        ("04-learn","#overview-memory-cases"))
VIEWPORTS=((1440,1000),(1920,1080))

def capture(origin, report, progress, directory, source_sha):
    from playwright.sync_api import sync_playwright,expect
    rid=report["workflow_id"]
    case=progress["learn"]["case"]
    assert re.fullmatch(r"http://127\.0\.0\.1:[0-9]{4,5}",origin)
    assert int(origin.rsplit(":",1)[1]) not in (7770,7777,7790)
    assert re.fullmatch(r"[a-f0-9]{40}",source_sha) and re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
    assert progress["run_id"]==rid and progress["state"]=="RECOVERED"
    directory=Path(directory)
    directory.mkdir(mode=0o700,exist_ok=False)
    manifest={"classification":"REAL_CHROMIUM_AUTONOMOUS_READBACK","source_sha":source_sha,
              "run_id":rid,"case_id":case["case_id"],"journal_sha256":progress["journal_sha256"],
              "production_authorized":False,"browser_triggered_action":False,"result":"INCOMPLETE","captures":[]}
    def save():
        tmp=directory/"manifest.tmp"
        tmp.write_text(json.dumps(manifest,sort_keys=True))
        tmp.replace(directory/"manifest.json")
    save()
    errors=[];posts=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            for w,h in VIEWPORTS:
                page=browser.new_page(viewport={"width":w,"height":h},device_scale_factor=1)
                page.on("pageerror",lambda e:errors.append(str(type(e).__name__)))
                page.on("request",lambda r:posts.append(r.url) if r.method=="POST" and r.url.startswith(origin+"/api/") else None)
                def screenshot(index):
                    stage,selector=STAGES[index]
                    anchor=page.locator(selector)
                    expect(anchor).to_be_visible(timeout=30000)
                    anchor.evaluate('(e)=>{e.scrollIntoView({block:"start",behavior:"instant"});window.scrollBy(0,-36)}')
                    blob=page.screenshot(full_page=False,scale="css",animations="disabled",timeout=30000)
                    assert 1024<len(blob)<=20_000_000 and blob[:16]==b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
                    assert struct.unpack(">II",blob[16:24])==(w,h)
                    name=f"{stage}-{w}x{h}.png"
                    (directory/name).write_bytes(blob)
                    manifest["captures"].append({"file":name,"stage":stage,"selector":selector,
                        "viewport":{"width":w,"height":h},"sha256":hashlib.sha256(blob).hexdigest(),
                        "bytes":len(blob),"run_id":rid})
                    save()
                page.goto(origin,wait_until="domcontentloaded")
                page.locator("#overview-persisted-refresh").click()
                expect(page.locator("#overview-persisted-status")).to_contain_text("persisted DEMO runs",timeout=30000)
                expect(page.locator("#overview-persisted")).to_contain_text(rid)
                screenshot(0)
                page.locator("#overview-persisted").select_option(rid)
                page.locator("#overview-persisted-open").click()
                expect(page.locator("#overview-identity")).to_contain_text(rid,timeout=30000)
                expect(page.locator("#overview-identity")).to_contain_text(report["action_receipt"]["binding"]["incident_id"])
                for ref in report["verification"]["original_evidence"]:
                    expect(page.locator("#overview-evidence")).to_contain_text(ref["evidence_id"]+" · "+ref["payload_hash"])
                screenshot(1)
                with page.expect_response(lambda r:r.url==origin+"/api/v1/autonomous-progress?run_id="+rid,timeout=30000) as event:
                    page.locator("#overview-autonomy-read").click()
                assert event.value.ok and event.value.json()==progress
                expect(page.locator("#overview-autonomy-state")).to_have_text("Persisted RECOVERED · LAB only / DENY",timeout=30000)
                expect(page.locator("#overview-autonomy-cards")).to_contain_text("Recorded RECOVERED")
                expect(page.locator("#overview-autonomy-cards")).to_contain_text("historical reference")
                screenshot(2)
                with page.expect_response(lambda r:r.url==origin+"/api/v1/resolution-memory?run_id="+rid,timeout=30000) as event:
                    page.locator("#overview-memory-read").click()
                data=event.value.json()
                assert event.value.ok and data["cases"]==[progress["learn"]]
                expect(page.locator("#overview-memory-cases")).to_contain_text("RECOVERED · measured LAB reference")
                expect(page.locator("#overview-memory-cases")).to_contain_text(case["comparison_run_id"])
                screenshot(3)
                page.close()
            assert not errors and not posts and len(manifest["captures"])==8
            manifest["result"]="PASS"
            manifest["browser_command_count"]=0
            save()
        finally:browser.close()
    return manifest

def export(source_sha,root,output):
    import zipfile
    import os
    assert re.fullmatch(r"[a-f0-9]{40}",source_sha) and os.getuid()==1000
    root=Path(root)
    assert root==Path("/audit") and root.resolve()==root
    with zipfile.ZipFile(output,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for folder in ("autonomous","autonomous-2"):
            d=root/folder/"autonomous-browser"
            if not d.exists():continue
            assert d.resolve()==d
            p=d/"manifest.json"
            assert p.is_file() and not p.is_symlink()
            raw=p.read_bytes()
            assert len(raw)<=65536
            m=json.loads(raw)
            assert m["source_sha"]==source_sha and m["classification"]=="REAL_CHROMIUM_AUTONOMOUS_READBACK"
            assert m["production_authorized"] is False and m["browser_triggered_action"] is False
            assert m["result"] in ("PASS","INCOMPLETE") and re.fullmatch(r"RUN-[A-F0-9]{16}",m["run_id"])
            assert re.fullmatch(r"LEARN-[a-f0-9]{64}",m["case_id"]) and re.fullmatch(r"[a-f0-9]{64}",m["journal_sha256"])
            expected=[(stage,selector,w,h) for w,h in VIEWPORTS for stage,selector in STAGES]
            assert len(m["captures"])<=8
            if m["result"]=="PASS":assert len(m["captures"])==8 and m["browser_command_count"]==0
            for item,(stage,selector,w,h) in zip(m["captures"],expected):
                name=f"{stage}-{w}x{h}.png"
                assert item["file"]==name and item["stage"]==stage and item["selector"]==selector
                assert item["run_id"]==m["run_id"] and item["viewport"]=={"width":w,"height":h}
                p=d/name
                assert p.is_file() and not p.is_symlink()
                blob=p.read_bytes()
                assert 1024<len(blob)<=20_000_000 and len(blob)==item["bytes"]
                assert blob[:16]==b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' and struct.unpack(">II",blob[16:24])==(w,h)
                assert hashlib.sha256(blob).hexdigest()==item["sha256"]
                z.writestr(folder+"/"+name,blob)
            z.writestr(folder+"/manifest.json",raw)

if __name__=="__main__":
    import sys
    export(sys.argv[1],"/audit",sys.stdout.buffer)
