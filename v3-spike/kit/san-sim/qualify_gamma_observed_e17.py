"""Chromium LAB bridge to the private reader. No HTTP endpoint or public credentials."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright, expect
import qualify_observed_e17_runtime as runtime
from gamma_observed_e17 import gamma_ontap_panel

HERE = Path(__file__).resolve().parent


class GammaTests(runtime.RuntimeFixture):
    def test_private_projection(self):
        self.attach_exchange()
        self.lab.grant()
        self.codes.clear()

        def read(run):
            return gamma_ontap_panel(self.lab.request, run, scoped=self.lab.scoped,
                                     owners=self.lab.owners, grant_store=self.lab.grants,
                                     plays=self.store, adapter=self.adapter)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
            page = browser.new_page()
            page.route("**/*", lambda route: route.abort())
            page.route("http://127.0.0.1/", lambda r: r.fulfill(
                content_type="text/html; charset=utf-8", body=Path(os.environ["GAMMA_OPERATOR"]).read_text()))
            page.goto("http://127.0.0.1/#e17-recovery")
            page.set_default_timeout(6000)
            page.expose_function("privateReader", read)
            page.add_script_tag(path=str(HERE / "gamma_observed_e17.js"))
            page.evaluate("mountGammaOntap(privateReader)")
            page.locator("#e17-original").fill(runtime.RUN)
            panel = page.locator("#ontap-e17")
            button = panel.get_by_role("button", name="Lire les observations", exact=True)
            ids = [r["evidence_id"] for r in self.exchange["acknowledgements"]]
            for w, h in ((1920,1080), (1600,1000), (1440,900)):
                page.set_viewport_size(dict(width=w, height=h))
                button.click()
                expect(panel.locator(".ot-phase code")).to_have_text(ids)
                expect(panel.locator(".ot-timeline code")).to_have_count(3)
                expect(panel.locator(".ot-timeline")).to_contain_text("Révision 2")
                expect(panel.locator(".ot-timeline code")).to_have_text(
                    [f"Révision {i+1} · {eid}" for i, eid in enumerate(ids)])
                expect(panel).to_contain_text("Diagnostic IA non exécuté")
                expect(panel.locator("strong")).to_have_text(
                    ["2 / 2 chemins actifs", "1 / 2 chemin actif", "2 / 2 chemins actifs"])
                self.assertTrue(panel.evaluate("el => el.scrollWidth <= el.clientWidth"))
                panel.screenshot(path=f"gamma-ontap-{w}x{h}.png")
            self.assertEqual(self.codes, [200] * 9)
            page.locator("#e17-original").fill("")
            expect(panel.locator("code")).to_have_count(0)
            page.locator("#e17-original").fill(runtime.RUN)
            self.lab.grants.revoke(self.scope)
            button.click()
            expect(panel).to_contain_text("indisponibles")
            expect(panel.locator("code")).to_have_count(0)
            self.assertEqual(self.codes, [200] * 9)
            browser.close()
