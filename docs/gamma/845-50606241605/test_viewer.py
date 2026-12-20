import base64
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": 1920, "height": 1080}, offline=True)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("request", lambda r: errors.append(r.url) if r.url.startswith("http") else None)
    page.goto(Path("GAMMA-paiement.html").resolve().as_uri())
    assert page.locator("#prev").is_disabled()
    for i, stem in enumerate(("gamma-context", "gamma-verify", "temporal-history")):
        if i:
            page.keyboard.press("ArrowRight")
        shot = page.locator("#shot")
        assert shot.evaluate("async img => {await img.decode(); return [img.naturalWidth,img.naturalHeight]}") == [1920, 1080]
        assert base64.b64decode(shot.get_attribute("src").split(",", 1)[1]) == Path(stem + "-1920x1080.png").read_bytes()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight")
        page.locator("#frame").click()
        assert shot.bounding_box()["width"] == 1920
        page.keyboard.press("Escape")
        assert page.locator("#frame").get_attribute("aria-pressed") == "false"
    assert page.locator("#next").is_disabled()
    page.locator("nav button").first.click()
    assert page.locator("#prev").is_disabled()
    assert not errors, errors
    browser.close()
