"""Exercise the actual GAMMA HTML with drafts from the repository mock codec.
No product services or physical storage are accessed; captures are source LAB fixtures.
"""
import hashlib
import json
import os
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial
from threading import Thread
from playwright.sync_api import sync_playwright, expect

fixtures=Path(os.environ["STORAGE_DEMO_FIXTURE_DIR"]).resolve()
out=Path(os.environ["STORAGE_DEMO_CAPTURE_DIR"]).resolve()
out.mkdir(parents=True,exist_ok=True)
root=Path(__file__).resolve().parents[1]/"vertical"

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

http=ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=str(root)))
thread=Thread(target=http.serve_forever,daemon=True)
thread.start()
captures=[]
try:
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            for width,height in [(1920,1080),(1440,900)]:
                page=browser.new_page(viewport={"width":width,"height":height})
                errors=[]
                page.on("pageerror",lambda e: errors.append(str(e)))
                page.goto(f"http://127.0.0.1:{http.server_port}/operator.html")
                page.get_by_role("link",name="Scénarios LAB",exact=True).click()
                expect(page.locator("#enterprise-discovery")).to_be_visible()
                expect(page.locator("#novashop-discovery")).to_be_visible()
                expect(page.get_by_role("link",name="Choisir un scénario multidomaine")).to_have_attribute("href","#enterprise-discovery")
                page.get_by_role("link",name="Relecture NovaShop S3 physique E34").click()
                expect(page.locator("#nova-e34-physical")).to_be_visible()
                page.get_by_role("link",name="Simulation stockage").click()
                expect(page.locator("#storage-demo")).to_be_visible()
                for family,order,metric,expected in [
                    ("nas",[2,0,1],"NFS disponible",["Oui","Non","Oui"]),
                    ("san",[0,1,2],"Cible dans le RPO",["Non","Non","Oui"])
                ]:
                    page.locator("#storage-demo-files").set_input_files(
                        [str(fixtures/f"{family}-{i}.json") for i in order])
                    expect(page.locator("#storage-demo-status")).to_have_text(
                        "3 observation(s) simulée(s), intégrité interne vérifiée / DENY.")
                    revs=["1","2","3"] if family=="nas" else ["2","3","4"]
                    expect(page.locator("#storage-demo-head th")).to_have_text(
                        ["Observation",*[f"Révision {r}" for r in revs]])
                    table=page.locator("#storage-demo-rows tr")
                    def cells(label):
                        return table.filter(has=page.locator("th",has_text=label)).locator("td")
                    expect(cells(metric)).to_have_text(expected)
                    if family=="san":
                        expect(cells("Lien réplication disponible")).to_have_text(["Non","Oui","Oui"])
                        symptoms=["Lien de réplication indisponible","Lien disponible · hors RPO","Lien disponible · dans le RPO"]
                    else:
                        expect(cells("SMB disponible")).to_have_text(["Oui","Oui","Oui"])
                        symptoms=["NFS disponible","NFS indisponible","NFS disponible"]
                    expect(cells("État du symptôme simulé")).to_have_text(symptoms)
                    page.locator("#storage-demo-title").evaluate("(e)=>e.scrollIntoView({block:'start'})")
                    name=f"storage-{family}-{width}x{height}.png"
                    page.screenshot(path=str(out/name))
                    captures.append({"file":name,"width":width,"height":height,"sha256":hashlib.sha256((out/name).read_bytes()).hexdigest()})
                page.locator("#storage-demo-clear").click()
                expect(page.locator("#storage-demo-results")).to_be_hidden()
                page.locator("#storage-demo-files").set_input_files(
                    [str(fixtures/"nas-0.json"),str(fixtures/"san-0.json")])
                expect(page.locator("#storage-demo-status")).to_contain_text("UNKNOWN / DENY")
                expect(page.locator("#storage-demo-results")).to_be_hidden()
                assert not errors,errors
                page.close()
        finally:
            browser.close()
finally:
    http.shutdown()
    http.server_close()
    thread.join(timeout=5)
(out/"manifest.json").write_text(json.dumps({
    "classification":"SOURCE_LAB_SIMULATOR_FIXTURE_BROWSER_ONLY",
    "source_sha":os.environ["GAMMA_CAPTURE_SHA"],
    "result":"PASS","production_authorized":False,"physical_io_verified":False,
    "captures":captures},indent=2)+"\n")
print("GAMMA simulation reader desktop: PASS — 4 captures")
