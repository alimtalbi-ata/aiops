"""E36.1 HD, synthetic transport, real SQLite and GAMMA HTTP."""
import re
import unittest
from threading import Thread
from playwright.sync_api import sync_playwright, expect
from http_demo import server
import test_dgx_advisory as fixtures


class GammaHD(unittest.TestCase):
    def test_shared_fallback(self):
        f = fixtures.RoutedReviews()
        self.addCleanup(f.doCleanups)
        f.setUp()
        runtime = f.runtime()
        m = runtime.execute_modeled(lambda: f.projection)
        d = runtime.execute_dependency(lambda _: f.archive, fixtures.RID)
        self.assertEqual(len(f.calls), 7)
        with server() as http, sync_playwright() as pw:
            http.ai_runtime = runtime
            thread = Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                browser = pw.chromium.launch()
                page = browser.new_page(viewport=dict(width=1920, height=1080))
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(f"http://127.0.0.1:{http.server_port}/")
                page.locator("header details > summary").first.click()
                with page.expect_response(lambda r: r.url.endswith("/api/v1/ai-runtime/status") and r.ok):
                    page.locator("#dgx-routing-refresh").click()
                expect(page.locator("#dgx-routing-state")).to_have_text(re.compile("^OPEN .*3 "))
                page.evaluate("""([m,p,d])=>{
                  modeledCheckReceipt(m,p);
                  dependencyReviewView(d,d.assessment,d.review_id);
                  for(const [a,v] of [[m,"E30_V2"],[d.assessment,"E31_V1"]]){
                    if(a.state!=="DISPUTED")throw Error("state");
                    for(const c of a.invocations){
                      const s=invocationDetails(c,v).join(" ");
                      if(!s.includes("qwen3.5:9b")||!s.includes(c.dgx_attempt?"Tentative DGX":"Aucune tentative"))throw Error("route");
                      let rejected=false;
                      try{invocationDetails({...c,model:"unknown"},v)}catch{rejected=true}
                      if(!rejected)throw Error("invalid fallback accepted");
                    }
                  }
                }""", [m, f.projection, d])
                self.assertEqual(len(f.calls), 7)
                self.assertFalse(errors, errors)
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                page.screenshot(path="gamma-e36-hd.png")
                browser.close()
            finally:
                http.shutdown()
                thread.join()
