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

def inspect_dossiers(page, out, width, height, offline=False):
    """Use only the ordinary operator navigation. Neither endpoint nor fixture injection."""
    shots = []
    surface = page.locator("#gamma-dossiers #surface")
    if not offline:
        page.locator("#gamma-dossiers-open").click()
    expect(surface.locator(".queue tbody tr")).to_have_count(2)
    def capture(name):
        shot = out / f"gamma-noc-{name}-{width}x{height}.png"
        page.screenshot(path=str(shot), animations="disabled")
        size = surface.evaluate("el=>[el.clientWidth,el.clientHeight,el.scrollWidth,el.scrollHeight]")
        if size[2] > size[0]+1 or size[3] > size[1]+1:
            raise ValueError(f"{name} overflow {size}")
        require(surface.locator(".scroller").evaluate_all("els=>els.every(el=>el.scrollWidth<=el.clientWidth+1)"))
        shots.append({"screenshot":shot.name,"sha256":hashlib.sha256(shot.read_bytes()).hexdigest()})
    if not offline:
        capture("releve")
    for code, state, run, foreign, last in (
        ("E34","RESOLVED","RUN-EB1620BEB14FEF14","RUN-94158055D713B6A4","200"),
        ("E32","BLOCKED","RUN-94158055D713B6A4","RUN-EB1620BEB14FEF14","0/5")):
        surface.locator(f"[data-filter={state}]").click()
        expect(surface.locator(".queue tbody tr")).to_have_count(1)
        surface.locator(f"[data-case={code}]").click()
        expect(surface).to_contain_text(run)
        expect(surface).not_to_contain_text(foreign)
        expect(surface.locator(".measures tbody td").last).to_have_text(last)
        expect(surface).to_contain_text("79,90 €" if code=="E34" else "Ne pas clôturer")
        expect(surface.locator("input,textarea,form,a")).to_have_count(0)
        if not offline:
            capture(code)
        surface.locator("[data-tab=analysis]").click()
        expect(surface.locator("tbody tr")).to_have_count(2)
        expect(surface).to_contain_text("42,07 s" if code=="E34" else "44,46 s")
        if not offline:
            capture(code+"-ia")
        surface.locator("[data-tab=proof]").click()
        expect(surface).to_contain_text(run)
        expect(surface).not_to_contain_text(foreign)
        expect(surface).to_contain_text("16677069486" if code=="E34" else "16628408685")
        if not offline:
            capture(code+"-preuves")
        surface.locator("[data-back]").click()
        expect(surface.locator(f"[data-case={code}]")).to_be_focused()
        surface.locator("[data-filter=all]").click()
    if not offline:
        surface.locator("[data-exit]").click()
        expect(page.locator("#gamma-dossiers")).not_to_be_visible()
        expect(surface).to_be_empty()
    return shots


def inspect_offline(browser, file):
    # All requests after loading local bytes must remain absent.
    page = browser.new_page(viewport={"width":1440,"height":900})
    errors, requests = [], []
    page.on("pageerror", lambda e:errors.append(str(e)))
    page.on("request", lambda r:requests.append(r.url))
    page.goto(file.resolve().as_uri())
    inspect_dossiers(page, file.parent, 1440, 900, offline=True)
    require(not errors and requests==[file.resolve().as_uri()])
    changed=file.with_name("altered.html")
    try:
        changed.write_text(file.read_text().replace("RUN-EB1620BEB14FEF14","RUN-0000000000000000"))
        page.goto(changed.resolve().as_uri())
        expect(page.locator("#gamma-dossiers [role=alert]")).to_contain_text("Ouverture refusée")
        expect(page.locator("#gamma-dossiers [data-case]")).to_have_count(0)
        require(not errors and requests==[file.resolve().as_uri(),changed.resolve().as_uri()])
    finally:
        changed.unlink(missing_ok=True)
        page.close()


def run(archive,out,sha,terminal=None,dossiers=None):
    raw=archive.read_bytes();require(hashlib.sha256(raw).hexdigest()==PIN)
    out.mkdir(parents=True,exist_ok=True)
    records=[];noc=[]
    with serve() as url,sync_playwright() as pw:
        browser=pw.chromium.launch()
        try:
            sizes = [(1920,1080),(1440,900)]
            if dossiers:
                from gamma_dossiers import projection,export
                html = export((ROOT/"operator.html").read_text(), projection(*dossiers))
                offline = out/"GAMMA-NOC.html"
                offline.write_text(html, encoding="utf-8")
                sizes.append((1600,1000))
            for width,height in sizes:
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
                    inp=page.locator("#nova-terminal-file")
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
                if dossiers:
                    noc.extend(inspect_dossiers(page,out,width,height))
                if requests or errors:
                    raise ValueError(f"unwanted requests {len(requests)}, page errors {errors[:1]}")
                records.append({"viewport":[width,height],"screenshot":screenshot.name,
                                "sha256":hashlib.sha256(screenshot.read_bytes()).hexdigest(),
                                "tamper_rejected":True,"clear_verified":True,"new_http_requests":0})
                page.close()
            if dossiers:
                inspect_offline(browser, offline)
        finally:browser.close()
    result={"classification":"GAMMA_NOVASHOP_RETAINED_REPLAY_BROWSER","result":"PASS","source_sha":sha,
            "audit_run":49040643796,"audit_sha256":PIN,"captures":records,
            "live_service_readback":False,"production_authorized":False}
    if dossiers:
        result.update(dossier_captures=noc, offline_verified=True, altered_projection_rejected=True,
                      new_replay_requests=0, dossier_sources=[49117451819,49002041790],
                      offline_sha256=hashlib.sha256(offline.read_bytes()).hexdigest())
    (out/"browser-audit.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("archive",type=Path);p.add_argument("out",type=Path);p.add_argument("--source-sha",required=True)
    p.add_argument("--terminal",type=Path)
    p.add_argument("--dossiers",type=Path,nargs=2)
    a=p.parse_args();run(a.archive,a.out,a.source_sha,a.terminal,a.dossiers)
