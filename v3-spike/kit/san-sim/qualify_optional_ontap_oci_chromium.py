"""Qualify the actually running optional ONTAP OCI over host-loopback HTTP.

Synthetic fixture is uploaded from disk by Playwright, never served by the OCI.
No Enterprise/GAMMA access or authenticated readback is exercised.
"""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect
from qualify_storage_playback import check_playback

HERE = Path(__file__).resolve().parent
BUNDLE = HERE / "ui_synthetic_ontap_operator_bundle.json"
TIMELINE = HERE / "observed_source_timeline.html"
VIEWPORTS = ((1920, 1080), (1600, 1000), (1440, 900))
OUT = HERE / "timeline-screenshots"


def verify_timeline(response, expected):
    if response.status != 200 or response.body() != expected:
        raise AssertionError("Running timeline differs from the checked-out HTML")


def check_expanded(page, width, height):
    if width == 1920:
        counts = page.evaluate("""() => {
          const ids = new Set();
          const by = id => document.getElementById(id);
          let catchups = 0;
          for (const choose of document.querySelectorAll('#rows button')) {
            choose.click();
            ids.add(by('identity').textContent);
            by('focus').click();
            const phases = [...by('steps').children].map(el => el.dataset.phase);
            for (const [i,phase] of phases.entries()) {
              const card = by('history').lastElementChild;
              if (!card || card.dataset.phase !== phase || by('history').childElementCount !== i+1 ||
                  !card.getBoundingClientRect().width || by('history').scrollWidth > by('history').clientWidth)
                throw Error(by('identity').textContent + ' ' + phase);
              if (phase === 'CATCHING_UP') catchups++;
              by('next').click();
            }
            by('focus').click();
          }
          return [ids.size,catchups];
        }""")
        assert counts == [42, 18], counts
        print("STORAGE_EXPANDED_42_SCENARIOS_18_CATCHUPS_PASS")
    history = page.locator("#history strong")
    search = page.locator("#search")
    search.fill("FlashBlade quota")
    page.locator("#next").click()
    page.locator("#focus").click()
    expect(history).to_have_text(["35 Gio", "0 Gio"])
    page.locator("#next").click()
    expect(history).to_have_text(["35 Gio", "0 Gio", "25 Gio"])
    page.screenshot(path=str(OUT / f"oci-ontap-nas-quota-{width}x{height}.png"))
    page.locator("#previous").click()
    expect(history).to_have_text(["35 Gio", "0 Gio"])
    page.keyboard.press("Escape")
    expect(search).to_have_value("FlashBlade quota")
    expect(page.locator("#steps [aria-current]")).to_have_text("Dégradation")
    search.fill("PowerMax replication-link")
    page.locator("#focus").click()
    expect(history).to_have_text(["30 s"])
    for _ in range(2):
        page.locator("#next").click()
    expect(page.locator("#history [aria-current]")).to_contain_text("Rattrapage")
    expect(history).to_have_text(["30 s", "1800 s", "1800 s"])
    page.locator("#next").click()
    expect(history).to_have_text(["30 s", "1800 s", "1800 s", "30 s"])
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(OUT / f"oci-ontap-san-replication-{width}x{height}.png"))
    page.locator("#focus").click()
    page.locator("#clear").click()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:18773")
    args = parser.parse_args()
    parsed = urlsplit(args.origin)
    if (parsed.scheme != "http" or parsed.hostname != "127.0.0.1"
            or parsed.port != 18773 or parsed.username or parsed.password
            or parsed.path or parsed.query or parsed.fragment):
        parser.error("--origin must be exactly http://127.0.0.1:18773")
    if not BUNDLE.is_file():
        parser.error("generate the local synthetic bundle first")
    expected = TIMELINE.read_bytes()
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        for width, height in VIEWPORTS:
            page = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            response = page.goto(args.origin + "/launch", wait_until="load")
            assert response is not None and response.status == 200
            expect(page.get_by_role("heading", name="Extension Demo ONTAP")).to_be_visible()
            page.get_by_role("link", name="Jouer la perte de chemin ONTAP").click()
            expect(page).to_have_url(args.origin + "/ontap")
            cards = page.locator("#frames strong")
            expect(cards).to_have_text(["2 / 2 chemins actifs"])
            page.locator("#next").click()
            expect(page.locator("#a")).to_contain_text("indisponible")
            expect(page.locator("#b")).to_have_text("Chemin B · actif")
            page.locator("#next").click()
            expect(cards).to_have_text(["2 / 2 chemins actifs", "1 / 2 chemin actif", "2 / 2 chemins actifs"])
            expect(page.locator("#a")).to_have_text("Chemin A · actif")
            assert "EVD-" not in page.locator("body").inner_text()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.screenshot(path=str(OUT / f"oci-ontap-panel-{width}x{height}.png"))
            page.locator("#next").click()
            expect(cards).to_have_count(1)
            page.locator("#next").click()
            page.locator("#reset").click()
            expect(cards).to_have_text(["2 / 2 chemins actifs"])
            page.get_by_role("link", name="Accueil Demo").click()
            page.get_by_role("link", name="Explorer les 42 scénarios de stockage").click()
            expect(page).to_have_url(args.origin + "/storage")
            check_playback(page, args.origin, OUT / f"oci-ontap-storage-{width}x{height}.png")
            check_expanded(page, width, height)
            page.get_by_role("link", name="Accueil Demo").click()
            expect(page).to_have_url(args.origin + "/launch")
            with page.expect_response(args.origin + "/") as navigation:
                page.get_by_role("link", name="Ouvrir la chronologie ONTAP").click()
            verify_timeline(navigation.value, expected)
            expect(page).to_have_url(args.origin + "/")
            page.locator("#bundle-file").set_input_files(str(BUNDLE))
            expect(page.locator("#content")).to_be_visible()
            expect(page.locator("#symptoms .metric")).to_have_count(3)
            assert page.locator(".phase").count() == 3
            assert page.locator(".flag").count() == 8
            assert page.locator("#fixture-warning").is_visible()
            assert "synthétique" in page.locator("#symptoms-status").inner_text()
            assert page.locator("#error").inner_text() == ""
            page.locator('.phase[data-phase="DEGRADED"] button').click()
            assert "1 chemin(s) actif(s) sur 2" in page.locator("#phase-focus").inner_text()
            page.locator('.phase[data-phase="RESTORED"] button').click()
            assert "2 chemin(s) actif(s) sur 2" in page.locator("#phase-focus").inner_text()
            assert page.locator("body").evaluate("(e) => e.scrollWidth <= innerWidth")
            assert not errors, errors
            page.screenshot(path=str(OUT / f"oci-ontap-{width}x{height}.png"), full_page=True)
            page.close()
        browser.close()
    print(json.dumps({"result": "OPTIONAL_OCI_HTTP_CHROMIUM_PASS",
                      "sha_qualified": "runtime supplied by operator, not inferred",
                      "viewports": [f"{w}x{h}" for w, h in VIEWPORTS],
                      "timeline_sha256": hashlib.sha256(expected).hexdigest(),
                      "synthetic_fixture_only": True,
                      "enterprise_connected": False,
                      "gamma_integration_qualified": False}, ensure_ascii=False))


if __name__ == "__main__":
    main()
