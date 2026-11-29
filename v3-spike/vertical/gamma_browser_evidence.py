"""Capture only explicit synthetic GAMMA UI panels; never network traces or raw secrets."""
import hashlib
import json
import re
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
