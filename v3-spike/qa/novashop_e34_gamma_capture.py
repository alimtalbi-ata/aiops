"""Capture the exact historical E34 original receipt in actual GAMMA.
Only local static HTTP and Playwright; no runtime, network appliance or incident injection.
"""
import argparse
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect
from novashop_e34_gamma_binding import (
    ARCHIVE_SHA256, E34_JSON_SHA256, RUN_ID, INCIDENT_ID, ADMISSION_ID,
    manifest, original_receipt, sha256,
)


def capture(archive, output, operator):
    body = original_receipt(archive)
    output.mkdir(parents=True, exist_ok=True)
    operator_sha = sha256(operator.read_bytes())

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(operator.parent)))
    thread = Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                for width, height in ((1920, 1080), (1440, 900)):
                    viewport = f"{width}x{height}"
                    page = browser.new_page(viewport={"width": width, "height": height})
                    page.goto(f"http://127.0.0.1:{http.server_port}/{operator.name}")
                    page.get_by_role("link", name="Relecture NovaShop S3 physique E34").click()
                    field = page.locator("#nova-e34-physical-file")
                    field.set_input_files({"name": "e34.json", "mimeType": "application/json", "buffer": body})
                    expect(page.locator("#nova-e34-physical-status")).to_contain_text("SHA-256 exact vérifié")
                    for name, value in (("run", RUN_ID), ("incident", INCIDENT_ID), ("admission", ADMISSION_ID)):
                        item = page.locator("#nova-e34-physical-" + name)
                        expect(item).to_have_text(value)
                    expect(page.locator("#nova-e34-physical-worker")).to_contain_text("5/5 contrôles")
                    page.locator("#nova-e34-physical-title").evaluate("(e)=>e.scrollIntoView({block:'start'})")
                    expect(page.locator("#nova-e34-physical-run")).to_be_in_viewport(ratio=1)
                    expect(page.locator("#nova-e34-physical-incident")).to_be_in_viewport(ratio=1)
                    expect(page.locator("#nova-e34-physical-admission")).to_be_in_viewport(ratio=1)
                    png = output / f"e34-gamma-{viewport}.png"
                    page.screenshot(path=str(png))
                    receipt = output / f"e34-browser-{viewport}.json"
                    receipt.write_text(json.dumps({
                        "capture_method": "PLAYWRIGHT_GAMMA_E34_HISTORICAL_REPLAY",
                        "run_id": RUN_ID, "original_archive_sha256": ARCHIVE_SHA256,
                        "e34_json_sha256": E34_JSON_SHA256, "gamma_operator_sha256": operator_sha,
                        "screenshot_sha256": sha256(png.read_bytes()), "viewport": [width, height],
                        "gamma_run_visible": True, "live_service_readback": False,
                        "production_authorized": False,
                    }, indent=2) + "\n")
                    bound = manifest(archive, png, claimed_run=RUN_ID, viewport=viewport, browser_receipt=receipt)
                    (output / f"e34-binding-{viewport}.json").write_text(json.dumps(bound, indent=2) + "\n")
                    modified = bytearray(body)
                    modified[30] ^= 1
                    field.set_input_files({"name": "altered.json", "mimeType": "application/json", "buffer": bytes(modified)})
                    expect(page.locator("#nova-e34-physical-status")).to_contain_text("UNKNOWN / DENY")
                    expect(page.locator("#nova-e34-physical-content")).to_be_hidden()
                    page.locator("#nova-e34-physical-clear").click()
                    expect(page.locator("#nova-e34-physical-status")).to_have_text("Aucune preuve chargée.")
                    page.close()
            finally:
                browser.close()
    finally:
        http.shutdown()
        http.server_close()
        thread.join(timeout=5)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--operator", type=Path, default=Path(__file__).resolve().parents[1] / "vertical/operator.html")
    args = p.parse_args()
    capture(args.archive, args.output, args.operator.resolve())
