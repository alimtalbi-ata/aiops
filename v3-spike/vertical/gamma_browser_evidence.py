"""Capture only explicit synthetic GAMMA UI panels; never network traces or raw secrets."""
import hashlib
import json
import re
import struct
from pathlib import Path


class BrowserEvidence:
    def __init__(self, directory, source_sha, classification):
        self.directory = Path(directory)
        if not re.fullmatch(r"[a-f0-9]{40}", source_sha or ""):
            raise ValueError("exact source SHA required")
        self.directory.mkdir(parents=True, exist_ok=True)
        self.manifest = {"source_sha": source_sha, "classification": classification,
                         "production_authorized": False, "result": "INCOMPLETE", "captures": []}
        self.save()

    def save(self):
        target = self.directory / "manifest.json"
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.manifest, indent=2, sort_keys=True) + "\n")
        temporary.replace(target)

    def capture(self, page, name, selector, *, run_id=None, verdict=None):
        if not re.fullmatch(r"[a-z0-9-]{1,96}", name):
            raise ValueError("invalid capture name")
        if not re.fullmatch(r"#[a-z0-9-]+", selector):
            raise ValueError("explicit panel selector required")
        if run_id is not None and not re.fullmatch(r"RUN-[A-F0-9]{16}", run_id):
            raise ValueError("invalid run")
        if any(c["file"] == name+".png" for c in self.manifest["captures"]):
            raise ValueError("duplicate capture")
        file = self.directory / (name+".png")
        locator = page.locator(selector)
        locator.screenshot(path=str(file), animations="disabled", timeout=30000)
        raw = file.read_bytes()
        if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw) < 1024:
            raise ValueError("invalid Chromium screenshot")
        self.manifest["captures"].append({"file":file.name,"stage":name,"selector":selector,
            "sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),
            "run_id":run_id,"verdict":verdict,"viewport":page.viewport_size})
        self.save()

    def complete(self):
        self.manifest["result"] = "PASS"
        self.save()

# Companion viewport evidence; keep the existing panel manifest and count intact.
DESKTOP_STAGES = ('01-catalogue','02-context-evidence','03-timeline','04-policy',
                  '05-hitl-request','06-hitl-approved','07-worker-submitted','08-verify-audit')
DESKTOP_VIEWPORTS = ((1440,1000),(1920,1080))
DESKTOP_ANCHORS = ('#queue-view','#overview-content','#enterprise-timeline','#overview-policy',
                   '#e17-operator-panel','#e17-operator-panel','#e17-operator-panel','#e17-state')

class DesktopEvidence:
    def __init__(self, directory, source_sha, run_id):
        if not re.fullmatch(r'[a-f0-9]{40}',source_sha or '') or not re.fullmatch(r'RUN-[A-F0-9]{16}',run_id or ''):
            raise ValueError('exact source and run required')
        self.directory=Path(directory)
        self.directory.mkdir(parents=True,exist_ok=True)
        if self.directory.is_symlink() or any(self.directory.iterdir()):
            raise ValueError('fresh evidence directory required')
        self.manifest=dict(source_sha=source_sha,run_id=run_id,
            classification='REAL_CHROMIUM_TO_PRODUCT_WORKER_DESKTOP_VIEWPORT',
            production_authorized=False,result='INCOMPLETE',captures=[])
        self.save()

    def save(self):
        tmp=self.directory/'manifest.tmp'
        tmp.write_text(json.dumps(self.manifest,indent=2,sort_keys=True)+'\n')
        tmp.replace(self.directory/'manifest.json')

    def capture(self,page,stage,panel_selector,verdict=None):
        entries=self.manifest['captures']
        index=len(entries)//len(DESKTOP_VIEWPORTS)
        if len(entries)%len(DESKTOP_VIEWPORTS) or index>=len(DESKTOP_STAGES) or stage!=DESKTOP_STAGES[index] or self.manifest['result']!='INCOMPLETE':
            raise ValueError('invalid stage order')
        if not re.fullmatch(r'#[a-z0-9-]+',panel_selector):raise ValueError('explicit panel selector required')
        if index==6 and verdict!='UNKNOWN' or index==7 and verdict not in ('RECOVERED','NOT_RECOVERED') or index<6 and verdict is not None:
            raise ValueError('invalid stage verdict')
        anchor=DESKTOP_ANCHORS[index]
        original=page.viewport_size
        if not original:raise ValueError('explicit viewport required')
        scroll=page.evaluate('() => [window.scrollX, window.scrollY]')
        try:
            for w,h in DESKTOP_VIEWPORTS:
                page.set_viewport_size(dict(width=w,height=h))
                page.locator(anchor).evaluate('(el) => {el.scrollIntoView({block:"start",inline:"nearest",behavior:"instant"}); window.scrollBy(0,-36)}')
                name=f'{stage}-{w}x{h}.png'
                blob=page.screenshot(animations='disabled',scale='css',full_page=False,timeout=30000)
                if (not 1024<len(blob)<=20_000_000 or blob[:16]!=b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
                        or struct.unpack('>II',blob[16:24])!=(w,h)):
                    raise ValueError('incorrect viewport PNG')
                (self.directory/name).write_bytes(blob)
                entries.append(dict(file=name,stage=stage,selector=panel_selector,anchor=anchor,
                    run_id=None if index==0 else self.manifest['run_id'],verdict=verdict,
                    viewport=dict(width=w,height=h),sha256=hashlib.sha256(blob).hexdigest(),bytes=len(blob)))
                self.save()
        finally:
            page.set_viewport_size(original)
            page.evaluate('(xy) => window.scrollTo(xy[0],xy[1])',scroll)

    def complete(self):
        if len(self.manifest['captures'])!=len(DESKTOP_STAGES)*len(DESKTOP_VIEWPORTS):
            raise ValueError('incomplete desktop evidence')
        self.manifest['result']='PASS'
        self.save()
