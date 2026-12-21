import base64
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": 1920, "height": 1080}, offline=True)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("request", lambda r: errors.append(r.url) if r.url.startswith("http") else None)
    page.goto(Path("GAMMA-1140.html").resolve().as_uri())
    assert "RUN-21CCEB0A51E95EA3 → RUN-C464880C2E2A9051" in page.locator("footer").inner_text()
    assert "Production interdite" in page.locator("header").inner_text()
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
        alternate = page.locator("#alternate")
        assert alternate.is_visible() == (i == 1)
        if i == 1:
            alternate.click()
            assert shot.evaluate("async img => {await img.decode(); return [img.naturalWidth,img.naturalHeight]}") == [1440, 900]
            assert base64.b64decode(shot.get_attribute("src").split(",", 1)[1]) == Path("gamma-verify-1440x900.png").read_bytes()
            page.locator("#frame").click()
            assert shot.bounding_box()["width"] == 1440
            page.keyboard.press("Escape")
            alternate.click()
            assert shot.evaluate("async img => {await img.decode(); return img.naturalWidth}") == 1920
    assert page.locator("#next").is_disabled()
    page.locator("nav button").first.click()
    assert page.locator("#prev").is_disabled()
    assert "7b3b9c0 · 50697577840" in page.locator("footer").inner_text()
    assert "L4 HOLD" in page.locator("header").inner_text()
    assert "e4e006c" not in page.locator("body").inner_text()
    assert not errors, errors
    browser.close()
