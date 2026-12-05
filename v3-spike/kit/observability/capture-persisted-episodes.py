"""Read-only native capture of an existing completed E12 LAB, not a fixture or campaign."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def require(ok,message):
    if not ok: raise RuntimeError(message)

def capture(origin,out):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted" and os.getuid()!=0,"disposable CI LAB only")
    sha=os.environ["GITHUB_SHA"]
    require(re.fullmatch(r"[a-f0-9]{40}",sha),"source SHA")
    u=urlsplit(origin)
    require(u.scheme=="http" and u.hostname=="127.0.0.1" and u.port not in (None,7770,7777,7790)
            and origin==f"http://127.0.0.1:{u.port}","dedicated loopback")
    require(out.is_dir() and not out.is_symlink() and not any(out.iterdir()),"fresh proof directory")
    opener=build_opener(ProxyHandler({}),NoRedirect())
    def read(path):
        with opener.open(origin+path,timeout=20) as response:
            raw=response.read(4194305)
            require(response.status==200 and len(raw)<=4194304,"bounded response")
            return json.loads(raw)
    d=read("/api/v1/enterprise-episodes")
    require(d["classification"]=="SYNTHETIC_MULTITICK_EPISODES_E12" and d["production_authorized"] is False
            and d["operational_decision"]=="DENY" and d["current_tick"]==8 and not d["unavailable_pre_e12_ticks"],"complete existing E12 world required")
    rows=d["records"]
    ids=sorted({r["episode_id"] for r in rows})
    require(len(rows)==32 and len(ids)==4,"episode inventory")
    related={}
    for r in rows:
        require(r["classification"]=="MODEL_GENERATED_EPISODE" and r["observed_recovery_established"] is False
                and r["causality_established"] is False and r["production_authorized"] is False,"modeled scope")
        for c in r["related_cases"]:
            rid=c["run_id"]
            require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid),"run identity")
            context=read("/api/v1/incident-context/dynamic?run_id="+rid)
            require(context["production_authorized"] is False and context["core"]["run"]["run_id"]==rid
                    and context["core"]["run"]["incident_id"]==c["incident_id"],"canonical incident mismatch")
            require({e["evidence_id"]:e["payload_hash"] for e in context["context"]["evidence"]}==
                    {e["evidence_id"]:e["payload_hash"] for e in c["evidence_refs"]},"canonical evidence mismatch")
            related[rid]=c
    require(len(related)==8,"eight distinct related case runs required")
    files={}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            page=browser.new_page(viewport={"width":1920,"height":1080},device_scale_factor=1,service_workers="block")
            page.route("**/*",lambda route:route.continue_() if urlsplit(route.request.url).netloc==u.netloc and route.request.method in ("GET","HEAD") else route.abort())
            page.goto(origin+"/",wait_until="domcontentloaded")
            page.locator("#episodes-read").click()
            expect(page.locator("#episode-select option")).to_have_count(4)
            for eid in ids:
                require(re.fullmatch(r"E12-[0-9]{4}-[A-Z_]+",eid),"episode identifier")
                page.locator("#episode-select").select_option(eid)
                view=page.locator("#episode-visual")
                expect(view.locator("article")).to_have_count(8)
                expect(view).to_contain_text("Policy DENY")
                for r in rows:
                    if r["episode_id"]==eid:
                        for c in r["related_cases"]:
                            expect(view).to_contain_text(c["run_id"])
                page.locator("#episodes-read").evaluate("(el) => el.scrollIntoView({block:'start'})")
                name=eid+".png"
                page.screenshot(path=str(out/name),animations="disabled")
                files[name]=hashlib.sha256((out/name).read_bytes()).hexdigest()
        finally: browser.close()
    require(len(set(files.values()))==4,"duplicate captures")
    require(read("/api/v1/enterprise-episodes")==d,"read-only journal changed")
    (out/"receipt.json").write_text(json.dumps({"classification":"V3_PERSISTED_MODELED_EPISODE_CAPTURE",
        "source_sha":sha,"workflow_run_id":os.getenv("GITHUB_RUN_ID"),"result":"PASS","episodes":ids,
        "modeled_ticks":32,"canonical_related_runs":sorted(related),"captures":files,
        "observed_recovery_established":False,"production_authorized":False},indent=2)+"\n")

if __name__=="__main__": capture(sys.argv[1],Path(sys.argv[2]))
