"""Read-only Chromium smoke and desktop captures for the GAMMA UI refonte.

This test does not claim that backend, E17 or signed OCI are qualified.
"""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright, expect

source = Path(__file__).resolve().parents[1] / "vertical" / "operator.html"
out = Path(os.environ.get("GAMMA_CAPTURE_DIR", "/tmp/gamma-ui-refonte"))
out.mkdir(parents=True, exist_ok=True)
assert source.is_file()
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    for width, height in ((1920, 1080), (1440, 900)):
        page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
        page.goto(source.as_uri(), wait_until="domcontentloaded")
        expect(page.locator(".gamma-noc-hero")).to_be_visible()
        expect(page.locator("#operator-overview")).to_be_visible()
        expect(page.locator("#overview-content")).to_be_hidden()
        expect(page.locator("#overview-persisted-status")).to_contain_text("UNKNOWN / DENY")
        expect(page.locator("#overview-persisted-open")).to_be_disabled()
        assert page.locator("#overview-evidence").count() == 1
        assert page.locator("#e17-state").count() == 1
        assert page.locator("#timeline-signals").count() == 1
        assert page.get_by_text("Evidence identifiers and SHA-256", exact=True).count() == 1
        assert page.locator("body").evaluate("(el) => el.scrollWidth <= window.innerWidth + 2"), "Horizontal page overflow"
        page.screenshot(path=str(out / f"gamma-noc-{width}x{height}.png"), full_page=True)
        page.close()
    browser.close()
print(f"PASS static Chromium GAMMA UI smoke and screenshots: {out}")
