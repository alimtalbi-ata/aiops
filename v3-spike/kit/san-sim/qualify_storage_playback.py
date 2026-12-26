"""Common checks for the packaged storage viewer and optional OCI launcher."""
from playwright.sync_api import expect


def check_playback(page, origin, screenshot=None):
    expect(page.locator("#total")).to_have_text("42")
    expect(page.locator("#session")).to_be_visible()
    search = page.locator("#search")
    active = page.locator('#steps [aria-current="step"]')
    current = page.locator("#metrics tr:first-child td:last-child")
    advance = page.locator("#next")
    timeline = page.get_by_role("link", name="Ouvrir la chronologie ONTAP")

    search.fill("ontap path-loss")
    expect(page.locator("#rows tr")).to_have_count(1)
    expect(current).to_have_text("2 / 2")
    advance.click()
    expect(current).to_have_text("1 / 2")
    with page.context.expect_page() as opened:
        timeline.click()
    detail = opened.value
    expect(detail).to_have_url(origin + "/observed_source_timeline.html")
    expect(detail.locator("#bundle-file")).to_be_visible()
    expect(detail.locator("#content")).to_be_hidden()
    detail.close()
    expect(current).to_have_text("1 / 2")
    advance.click()
    expect(active).to_have_text("Restauration")
    expect(current).to_have_text("2 / 2")

    search.fill("FlashBlade quota")
    expect(timeline).to_be_hidden()
    expect(current).to_have_text("35 Gio")
    advance.click()
    expect(current).to_have_text("0 Gio")
    advance.click()
    expect(current).to_have_text("25 Gio")

    search.fill("PowerMax")
    page.get_by_role("button", name="Choisir PowerMax · Rupture du lien de réplication").click()
    expect(active).to_have_text("Référence")
    advance.click()
    expect(current).to_have_text("Coupé")
    advance.click()
    expect(active).to_have_text("Rattrapage")
    expect(current).to_have_text("Actif")
    rpo = page.locator("#metrics tr").filter(has_text="Objectif respecté").locator("td:last-child")
    expect(rpo).to_have_text("Non")
    assert page.locator("body").evaluate("(e) => e.scrollWidth <= innerWidth")
    if screenshot:
        page.screenshot(path=str(screenshot), full_page=True)
    advance.click()
    expect(rpo).to_have_text("Oui")
    page.locator("#reset").click()
    expect(active).to_have_text("Référence")
    page.locator("#clear").click()
    expect(page.locator("#rows tr")).to_have_count(42)
