"""Browser qualification of the actual GAMMA operator page using retained evidence."""
import argparse
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import hashlib
import json
from pathlib import Path
import threading
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]/"vertical"
PIN="3775d5bd4f0840dd40468ad206a432398cacad5ddd3b44ce737eac0516d8c32a"

def require(ok):
    if not ok:raise ValueError("NovaShop replay browser qualification failed")

@contextmanager
def serve():
    with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(ROOT))) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:yield f"http://127.0.0.1:{server.server_port}/operator.html"
        finally:server.shutdown();thread.join(5)

def run(archive,out,sha):
    raw=archive.read_bytes();require(hashlib.sha256(raw).hexdigest()==PIN)
    out.mkdir(parents=True,exist_ok=True)
    records=[]
    with serve() as url,sync_playwright() as pw:
        browser=pw.chromium.launch()
        try:
            for width,height in ((1920,1080),(1440,900)):
                page=browser.new_page(viewport={"width":width,"height":height},device_scale_factor=1)
                errors=[]
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(url,wait_until="domcontentloaded")
                page.wait_for_load_state("networkidle")
                requests=[]
                page.on("request",lambda r:requests.append((r.method,r.url)))
                panel=page.locator("#nova-replay")
                input_=page.locator("#nova-replay-file")
                input_.set_input_files({"name":"retained-learn.json","mimeType":"application/json","buffer":raw})
                expect(page.locator("#nova-replay-status")).to_contain_text("Archive exacte vérifiée")
                expect(page.locator("#nova-replay-chain")).to_have_text("8/8")
                expect(page.locator("#nova-replay-verify")).to_have_text("5/5 PASS")
                expect(page.locator("#nova-replay-duration")).to_have_text("47.93 s")
                expect(page.locator("#nova-replay-models tr")).to_have_count(2)
                expect(page.locator("#nova-replay-checks li")).to_have_count(5)
                expect(page.locator("#nova-replay-identity")).to_contain_text("RUN-F9A42F9DBBB17009")
                expect(page.locator("#nova-replay-impact")).to_contain_text("commande rejouée sans doublon")
                panel.evaluate("(el)=>el.scrollIntoView({block:'start'})")
                require(panel.evaluate("(el)=>el.scrollWidth<=el.clientWidth+1"))
                screenshot=out/f"gamma-novashop-replay-{width}x{height}.png"
                page.screenshot(path=str(screenshot),animations="disabled")
                input_.set_input_files({"name":"altered.json","mimeType":"application/json","buffer":raw+b" "})
                expect(page.locator("#nova-replay-status")).to_contain_text("UNKNOWN / DENY")
                expect(page.locator("#nova-replay-content")).to_be_hidden()
                expect(page.locator("#nova-replay-chain")).to_be_empty()
                expect(page.locator("#nova-replay-impact")).to_be_empty()
                input_.set_input_files({"name":"retained-learn.json","mimeType":"application/json","buffer":raw})
                expect(page.locator("#nova-replay-content")).to_be_visible()
                page.locator("#nova-replay-clear").click()
                expect(page.locator("#nova-replay-content")).to_be_hidden()
                expect(page.locator("#nova-replay-models")).to_be_empty()
                require(not requests and not errors)
                records.append({"viewport":[width,height],"screenshot":screenshot.name,
                                "sha256":hashlib.sha256(screenshot.read_bytes()).hexdigest(),
                                "tamper_rejected":True,"clear_verified":True,"new_http_requests":0})
                page.close()
        finally:browser.close()
    result={"classification":"GAMMA_NOVASHOP_RETAINED_REPLAY_BROWSER","result":"PASS","source_sha":sha,
            "audit_run":49040643796,"audit_sha256":PIN,"captures":records,
            "live_service_readback":False,"production_authorized":False}
    (out/"browser-audit.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("archive",type=Path);p.add_argument("out",type=Path);p.add_argument("--source-sha",required=True)
    a=p.parse_args();run(a.archive,a.out,a.source_sha)
