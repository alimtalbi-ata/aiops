"""Install only the six reviewed S3 assets in the disposable Studio checkout."""
import hashlib
from pathlib import Path

base = Path("v3-spike/vertical")
source = Path("../s3-source") / base
handler = base / "http_demo.py"
studio = handler.read_text()
pins = (source / "http_demo.py").read_text()
changes = {}
for ticket in (2, 3, 4):
    for folder, ext in (("noc", "json"), ("demo-shots", "png")):
        name = f"{folder}/gamma-s3-{ticket}.{ext}"
        original = hashlib.sha256((base / name).read_bytes()).hexdigest()
        payload = (source / name).read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        key = f'"/{name}": '
        assert pins.count(key + f'"{digest}"') == 1
        assert studio.count(key + f'"{original}"') == 1
        studio = studio.replace(key + f'"{original}"', key + f'"{digest}"')
        changes[base / name] = payload
for target, payload in changes.items():
    target.write_bytes(payload)
handler.write_text(studio)
print("GAMMA_STUDIO_S3_RESOURCES_PASS", len(changes))
