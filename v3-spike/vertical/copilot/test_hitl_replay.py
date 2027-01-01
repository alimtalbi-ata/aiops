"""Offline regression for the S3 final report. Run with Python and Playwright."""
import json
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright


class HitlReplay(unittest.TestCase):
    def test_jumps(self):
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width, height in [(1440, 900), (1920, 1080)]:
                page = browser.new_page(viewport=dict(width=width, height=height))
                page.set_default_timeout(3000)
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.set_content('<div id="gamma-assistant"></div>')
                page.add_script_tag(path=str(Path(__file__).with_name("phase_viewer.js")))
                page.evaluate("""() => {
                  const root=document.querySelector("#gamma-assistant").attachShadow({mode:"open"});
                  root.innerHTML=`<dialog open id="casebook">
                    <div id="case-tabs"><button id="pick-2" aria-pressed="true"></button></div>
                    <div id="case-nav"><button id="phase-9" aria-pressed="true"></button></div>
                    <div id="case-log"><code>run2</code><code>ev2</code><code>inc2</code></div>
                    <pre id="case-report"></pre></dialog>`;
                  const assets={};
                  for(const title of ["journal","return","readback","request","channel","resume","audit"])
                    assets[title]={title,image:"data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="};
                  const c={assets,run:"run2",incident:"inc2",evidence:"ev2",sha256:"test",relay:{}};
                  const history=["Pris en charge","Signal qualifié","Extrait vérifié","RCA inconnue",
                    "Information demandée","Réponse reçue","Plan proposé","Refus"].map((title,n)=>({
                    title,i:[0,1,2,3,4,4,5,6][n],phase:"Phase",text:"privé-"+n,time:new Date(0).toISOString()
                  }));
                  installPhaseViewer({2:c},()=>({history,events:[],status:"Refus",next:"Réviser"}));
                }""")
                page.click("#summary-trace")
                self.assertIn("Revue indisponible", page.inner_text("#decision-trace"))
                self.assertNotIn("Critic · accord", page.inner_text("#decision-trace"))
                page.click("#summary-hitl")
                for slot, pos in enumerate([4, 5, 7]):
                    page.click("#summary-hitl")
                    page.locator(".review-jump").nth(slot).click()
                    self.assertEqual(page.input_value("#review-position"), str(pos))
                    self.assertTrue(page.locator("#review-position").evaluate("e=>e.matches(':focus')"))
                    self.assertEqual(page.inner_text("#summary-list article span"), f"privé-{pos}")
                    page.click("#summary-proof")
                    self.assertEqual(page.inner_text("#phase-title"), "resume" if pos == 7 else "request")
                    page.click("#phase-return")
                    with page.expect_download() as download:
                        page.click("#route-save")
                    raw = download.value.path().read_text()
                    self.assertNotIn("privé", raw)
                    bookmark = json.loads(raw)
                    self.assertEqual(bookmark["position"], pos)
                    self.assertEqual(bookmark["ticket"], 2)
                    page.locator("#route-file").set_input_files(download.value.path())
                    page.wait_for_selector("#route-reader[open]")
                    self.assertIn(bookmark["events"][pos], page.inner_text("#route-reader [aria-current]"))
                    page.click("#route-close")
                self.assertTrue(page.is_disabled("#review-next"))
                page.click("#review-prev")
                self.assertEqual(page.input_value("#review-position"), "6")
                self.assertFalse(errors, errors)
                page.close()
            browser.close()


if __name__ == "__main__":
    unittest.main()
