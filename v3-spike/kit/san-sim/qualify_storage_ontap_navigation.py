"""Desktop navigation through the actual optional Storage HTTP viewer."""
import json
import shutil
import tempfile
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
from gamma_storage_catalog import view
from qualify_storage_playback import check_playback
from multivendor_catalog import catalog

HERE = Path(__file__).resolve().parent

def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in ("gamma-storage-catalog.html", "observed_source_timeline.html", "serve_storage_catalog.py",
                     "gamma_storage_catalog.py", "multivendor_catalog.py", "array-model.mjs",
                     "nas-model.mjs", "storage-playback.mjs"):
            shutil.copyfile(HERE / name, root / name)
        (root / "gamma-storage-view.json").write_text(json.dumps(view(catalog())), encoding="utf-8")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        controller = HERE.parent / "release-lab" / "democtl.py"
        with subprocess.Popen([sys.executable, str(controller), "catalog", "storage",
                               str(root), "--port", str(port)], start_new_session=True) as server:
            try:
                for attempt in range(100):
                    if server.poll() is not None:
                        raise RuntimeError("democtl exited before readiness")
                    try:
                        with urlopen(base + "/", timeout=1) as response:
                            if response.status == 200:
                                break
                    except OSError:
                        time.sleep(0.1)
                else:
                    raise RuntimeError("democtl readiness timeout")
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    try:
                        for width, height in ((1920, 1080), (1600, 1000), (1440, 900)):
                            page = browser.new_page(viewport={"width": width, "height": height})
                            errors = []
                            page.on("pageerror", lambda e: errors.append(str(e)))
                            page.goto(base + "/")
                            check_playback(page, base)
                            assert not errors, errors
                            page.close()
                    finally:
                        browser.close()
            finally:
                import os, signal
                try:
                    os.killpg(server.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(server.pid, signal.SIGKILL)
                    server.wait(timeout=5)
    print(json.dumps({"result": "STORAGE_ONTAP_NAVIGATION_PASS", "gamma_integration_qualified": False}))

if __name__ == "__main__":
    main()
