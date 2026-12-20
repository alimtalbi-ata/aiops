from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import json
import hashlib
import base64

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width":1920,"height":1080}, offline=True)
    errors, network = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: network.append(r.url) if r.url.startswith(("http:", "https:")) else None)
    root = Path(__file__).resolve().parent
    expected = json.loads((root / "report.json").read_text())["screenshots"]
    for file in ("index.html", "GAMMA-845.html"):
        page.goto((root / file).as_uri())
        expect(page.locator("#prev")).to_be_disabled()
        for index, name in enumerate(sorted(expected, key=lambda x: (x[:2], x.endswith("citations")))):
            if index:
                page.keyboard.press("ArrowRight")
            expect(page.locator("#count")).to_have_text(f"ÉTAPE {index+1} / 7")
            page.locator("#shot").evaluate("img=>img.decode()")
            src = page.locator("#shot").get_attribute("src")
            raw = base64.b64decode(src.split(",",1)[1]) if file.startswith("GAMMA") else (root / src).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == expected[name]
            assert page.evaluate("document.body.scrollWidth <= innerWidth && document.body.scrollHeight <= innerHeight")
            assert page.locator("aside").evaluate("n=>n.scrollHeight<=n.clientHeight")
        expect(page.locator("#next")).to_be_disabled()
        page.locator("#frame").click()
        expect(page.locator("#frame")).to_have_attribute("aria-pressed","true")
        page.keyboard.press("Escape")
        page.locator("#prev").click()
        page.locator("#next").click()
        page.locator("nav button").first.click()
        expect(page.locator("#prev")).to_be_disabled()
        print(file, "7/7 verified")
    assert not errors and not network, (errors,network)
    browser.close()
