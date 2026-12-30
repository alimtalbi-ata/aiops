"""Archive navigation and stage binding with an isolated synthetic ingestion."""
from threading import Thread
import unittest
from playwright.sync_api import sync_playwright, expect
from http_demo import server, DEMO_SHOTS


class Gallery(unittest.TestCase):
    def test_gallery(self):
        with server() as http, sync_playwright() as pw:
            Thread(target=http.serve_forever, daemon=True).start()
            self.addCleanup(http.shutdown)
            browser = pw.chromium.launch()
            for width, height in ((1920,1080), (1440,900)):
                page = browser.new_page(viewport={"width":width,"height":height})
                page.set_default_timeout(5000)
                errors, seen = [], set()
                page.on("pageerror", lambda e: errors.append(str(e)))
                base = "http://127.0.0.1:%d" % http.server_port
                page.goto(base)
                self.assertEqual(page.request.get(base+"/demo-shots/unknown.png").status,404)
                def image(name):
                    path = "/demo-shots/"+name+".png"
                    img = page.locator("#gx-frame img")
                    expect(img).to_have_attribute("src",path)
                    img.evaluate("img => img.decode()")
                    self.assertEqual(img.evaluate("img=>[img.naturalWidth,img.naturalHeight]"),[1920,1080])
                    seen.add(path)
                for key, names in [
                    ("nova", ["novashop-1920x1080","grafana-novashop-1920x1080",
                              "grafana-s3-1920x1080","gamma-live-run-1920x1080"]),
                    ("payment", ["guided-1920-payment-"+str(i) for i in range(1,5)]),
                    ("latency", ["guided-1920-latency-1"]), ("nas", ["guided-1920-twin-1"])]:
                    page.click("#gx-"+key)
                    for i,name in enumerate(names):
                        if i:
                            page.click("#gx-forward")
                        image(name)
                        if width==1920 and (key=="nova" or key=="payment"):
                            page.screenshot(path=f"gallery-{key}-{i+1}.png")
                    if len(names)>1:
                        page.keyboard.press("ArrowLeft")
                        image(names[-2])
                    page.click("#gx-zoom")
                    expect(page.locator("#gx-frame")).to_have_class("zoom")
                    page.keyboard.press("Escape")
                    expect(page.locator("#gx-viewer")).to_be_hidden()
                self.assertEqual(seen,set(DEMO_SHOTS))
                run = "RUN-0123456789ABCDEF"
                page.route("**/api/v1/ingest/create", lambda route: route.fulfill(json={
                    "production_authorized":False,
                    "core":{"classification":"SYNTHETIC_CANONICAL_RUN","production_authorized":False,
                            "policy":"DENY","rca":"UNKNOWN","run":{"mode":"DEMO","run_id":run,
                            "incident_id":"INC-CI-INGEST-"+"a"*32}},
                    "stored_evidence":[{"evidence_id":"EVD-%016X"%i,"payload_hash":"a"*64} for i in range(4)]}))
                page.evaluate("()=>createDynamic(true)")
                page.evaluate("""run=>{
                  document.getElementById('overview-identity').textContent=run+' · fixture';
                  document.getElementById('overview-content').hidden=false;
                }""",run)
                for i in range(1,5):
                    page.locator('.gamma-journey [data-ux="%d"]'%i).click()
                    page.click("#gx-shot")
                    image("guided-1920-payment-"+str(i))
                    page.keyboard.press("Escape")
                page.evaluate("()=>selectDynamicRun(null)")
                expect(page.locator("#gx-shot")).to_be_hidden()
                self.assertEqual(errors,[])
                page.close()
            browser.close()
