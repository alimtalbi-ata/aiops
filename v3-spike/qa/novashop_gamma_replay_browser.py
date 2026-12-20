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

def run(archive,out,sha,terminal=None):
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
                # Follow the public operator navigation; hidden DOM is not a playable demo.
                panel=page.locator("#nova-replay")
                expect(panel).to_be_hidden()
                page.locator("header details > summary").click()
                page.locator('nav[aria-label="Accès techniques"] a[href="#nova-replay"]').click()
                expect(panel).to_be_visible()
                input_=page.locator("#nova-replay-file")
                expect(input_).to_be_visible()
                input_.set_input_files({"name":"retained-learn.json","mimeType":"application/json","buffer":raw})
                expect(page.locator("#nova-replay-status")).to_contain_text("Archive exacte vérifiée")
                expect(page.locator("#nova-replay-chain")).to_have_text("8/8")
                expect(page.locator("#nova-replay-verify")).to_have_text("5/5 PASS")
                expect(page.locator("#nova-replay-duration")).to_have_text("47.93 s")
                expect(page.locator("#nova-replay-models tr")).to_have_count(2)
                expect(page.locator("#nova-replay-checks li")).to_have_count(5)
                expect(page.locator("#nova-replay-identity")).to_contain_text("RUN-F9A42F9DBBB17009")
                panel.evaluate("(el)=>el.scrollIntoView({block:'start'})")
                require(panel.evaluate("(el)=>el.scrollWidth<=el.clientWidth+1"))
                screenshot=out/f"gamma-novashop-replay-{width}x{height}.png"
                page.screenshot(path=str(screenshot),animations="disabled")
                input_.set_input_files({"name":"altered.json","mimeType":"application/json","buffer":raw+b" "})
                expect(page.locator("#nova-replay-status")).to_contain_text("UNKNOWN / DENY")
                expect(page.locator("#nova-replay-content")).to_be_hidden()
                expect(page.locator("#nova-replay-chain")).to_be_empty()
                input_.set_input_files({"name":"retained-learn.json","mimeType":"application/json","buffer":raw})
                expect(page.locator("#nova-replay-content")).to_be_visible()
                page.locator("#nova-replay-clear").click()
                expect(page.locator("#nova-replay-content")).to_be_hidden()
                expect(page.locator("#nova-replay-models")).to_be_empty()
                if terminal is not None:
                    terminal_raw=terminal.read_bytes()
                    require(hashlib.sha256(terminal_raw).hexdigest()=="2592b6f2e1621b5881bebc4fd911eb08f2f0289c9c8a13ec020f9d2514dda8d5")
                    page.locator('nav[aria-label="Accès techniques"] a[href="#nova-terminal"]').click()
                    expect(page.locator("#nova-terminal")).to_be_visible()
                    inp=page.locator("#nova-terminal-file")
                    expect(inp).to_be_visible()
                    inp.set_input_files({"name":"e34.json","mimeType":"application/json","buffer":terminal_raw})
                    expect(page.locator("#nova-terminal-status")).to_contain_text("Preuve terminale exacte vérifiée")
                    expect(page.locator("#nova-terminal-transition")).to_have_text("CREATED v1 → RUNNING → RESOLVED v3")
                    expect(page.locator("#nova-terminal-verify")).to_have_text("5/5 PASS · Learn LAB persistant")
                    expect(page.locator("#nova-terminal-models tr")).to_have_count(2)
                    terminal_panel=page.locator("#nova-terminal")
                    terminal_panel.evaluate("(el)=>el.scrollIntoView({block:'start'})")
                    terminal_shot=out/f"gamma-novashop-terminal-{width}x{height}.png"
                    page.screenshot(path=str(terminal_shot),animations="disabled")
                    inp.set_input_files({"name":"altered.json","mimeType":"application/json","buffer":terminal_raw+b" "})
                    expect(page.locator("#nova-terminal-status")).to_contain_text("UNKNOWN / DENY")
                    expect(page.locator("#nova-terminal-content")).to_be_hidden()
                    inp.set_input_files({"name":"e34.json","mimeType":"application/json","buffer":terminal_raw})
                    expect(page.locator("#nova-terminal-content")).to_be_visible()
                    page.locator("#nova-terminal-clear").click()
                    expect(page.locator("#nova-terminal-models")).to_be_empty()
                    expect(page.locator("#nova-terminal-content")).to_be_hidden()
                    records.append({"viewport":[width,height],"screenshot":terminal_shot.name,
                                    "sha256":hashlib.sha256(terminal_shot.read_bytes()).hexdigest(),
                                    "terminal_run":"RUN-EB1620BEB14FEF14","terminal_archive_run":49117451819,
                                    "tamper_rejected":True,"clear_verified":True,"new_http_requests":0})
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
    p.add_argument("--terminal",type=Path)
    a=p.parse_args();run(a.archive,a.out,a.source_sha,a.terminal)
