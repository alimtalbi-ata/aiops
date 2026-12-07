"""Read the same fresh E32 LAB Run through the actual signed GAMMA operator UI."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler, Request

SOURCE = "5b3c3a0efd0f1f11110053a6d483cfa2439616ed"
PRODUCER = 47819922463
ORIGIN = "http://127.0.0.1:18080"

def require(ok, message):
    if not ok:
        raise ValueError(message)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def read(path):
    with build_opener(ProxyHandler({}),NoRedirect()).open(Request(ORIGIN+path),timeout=15) as response:
        raw=response.read(4194305)
        require(response.status==200 and 0<len(raw)<=4194304,"bounded GAMMA response")
        return json.loads(raw)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def main(root, cid, output):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("GITHUB_REF_NAME")=="qa/v3-enterprise-consolidated-cold-20261207"
            and os.getenv("GITHUB_RUN_ATTEMPT")=="1" and os.getuid()!=0,"disposable exact LAB")
    require(root==Path("/tmp/aiops-v3-rootless-ci") and root.resolve()==root and root.stat().st_uid==os.getuid()
            and root.stat().st_mode & 0o077==0,"private receiver")
    def load(name):
        p=root/name
        require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=1048576,"bounded receipt")
        return json.loads(p.read_bytes())
    cold=load("receiver-proof/receipt.json")
    images=load("receiver-proof/cold-images.json")
    joined=load("e32-action-proof/joined-cache-receipt.json")
    canonical=load("e32-action-proof/canonical-cache-receipt.json")
    claim=load("e32-action-claimed/tuple.json")
    require(cold["source_sha"]==joined["source_sha"]==canonical["source_sha"]==claim["source_sha"]==SOURCE
            and cold["producer_run"]==claim["producer_run"]==PRODUCER
            and cold["receiver_daemon"]==claim["receiver_daemon"]
            and cold["receiver_daemon"]==subprocess.check_output(["docker","info","--format","{{.ID}}"],text=True,timeout=15).strip()
            and cold["result"]=="PASS" and cold["gamma_archive_signed_readback"] is True,"same signed receiver")
    require(all(x["production_authorized"] is False for x in (cold,joined,canonical,claim))
            and canonical["classification"]=="E32_CACHE_ORIGINAL_SIGNALS_READBACK_ONLY"
            and canonical["operational_decision"]=="DENY" and canonical["learn_eligible"] is False
            and canonical["post_action_evidence_created"] is False,"read-only E32 proof")
    for k in ("run_id","incident_id","review_id","target_id","plan_sha256","component_verdict"):
        require(canonical[k]==joined[k],"different E32 Run")
    require(canonical["joined_receipt_sha256"]==digest(json.dumps(joined,sort_keys=True,separators=(",",":"),allow_nan=False).encode()),"joined receipt digest")
    rid,inc=canonical["run_id"],canonical["incident_id"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid) and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",inc),"incident identity")
    refs=canonical["original_signals"]
    require(set(refs)=={"O001","O002","O003"},"original signal inventory")
    expected={r["evidence_id"]:r["payload_hash"] for r in refs.values()}
    require(len(expected)==3 and all(re.fullmatch(r"EVD-[A-F0-9]{16}",k) and re.fullmatch(r"[a-f0-9]{64}",v) for k,v in expected.items()),"evidence identities")
    require(re.fullmatch(r"[a-f0-9]{64}",cid),"container ID")
    actual,=json.loads(subprocess.check_output(["docker","inspect",cid],timeout=30))
    require(actual["Id"]==cid and actual["Image"]==images["gamma"]["engine_image_id"]
            and actual["Config"]["Image"]==images["gamma"]["reference"]
            and actual["Config"]["User"]=="1000:1000" and actual["HostConfig"]["ReadonlyRootfs"]
            and not actual["HostConfig"]["Privileged"]
            and actual["HostConfig"]["PortBindings"]=={"18080/tcp":[{"HostIp":"127.0.0.1","HostPort":"18080"}]}
            and set(actual["NetworkSettings"]["Networks"])=={"v3-e32-signed-action_backend","v3-e32-signed-action_edge"}
            and all(m["Type"]=="volume" and m["Destination"]=="/audit" for m in actual["Mounts"])
            and len(actual["Mounts"])==1
            and not any(e.startswith(("AIOPS_V3_GAMMA_E32_ARCHIVE_LAB=","AIOPS_V3_GAMMA_HISTORY_LAB=","V3_E32_CACHE_","V3_DEPENDENCY_")) for e in actual["Config"]["Env"]),"stock signed GAMMA identity")
    route="/api/v1/incident-context/dynamic?run_id="+rid
    catalog=read("/api/v1/incident-catalog")
    item,=[x for x in catalog["items"] if x["run_id"]==rid]
    require(item["incident_id"]==inc and item["mode"]=="DEMO" and catalog["production_authorized"] is False,"catalogue Run")
    detail=read(route); context=detail["context"]; copilot=detail["copilot"]
    require(detail["binding"]=="VERIFIED_DYNAMIC_LAB_NODE" and detail["production_authorized"] is False
            and detail["core"]["run"]["run_id"]==context["run_id"]==copilot["run_id"]==rid
            and detail["core"]["run"]["incident_id"]==copilot["incident_id"]==inc
            and context["root"]==canonical["resource"] and context["policy"]=="DENY"
            and copilot["operational_decision"]=="DENY" and copilot["root_cause"]=="UNKNOWN","GAMMA context binding")
    require({e["evidence_id"]:e["payload_hash"] for e in context["evidence"]}==expected
            and {e["evidence_id"]:e["payload_hash"] for e in copilot["sources"]}==expected,"same original Evidence")
    output.mkdir(mode=0o700,exist_ok=False)
    receipt={"classification":"V3_E32_SIGNED_GAMMA_SAME_RUN_READBACK_ONLY","source_sha":SOURCE,
             "workflow_sha":os.environ["GITHUB_SHA"],"producer_run":PRODUCER,"receiver_daemon":cold["receiver_daemon"],
             "gamma_image_id":actual["Image"],"gamma_container_id":cid,"run_id":rid,"incident_id":inc,
             "component_verdict_from_joined_receipt":joined["component_verdict"],"core_status":item["status"],
             "original_signals":refs,"gamma_context_sha256":digest(json.dumps(detail,sort_keys=True,separators=(",",":")).encode()),
             "gamma_context_verified":True,"root_cause":"UNKNOWN","operational_decision":"DENY","production_authorized":False,
             "learn_eligible":False,"browser_qualified":False,"new_actions_by_reader":0,"new_inferences_by_reader":0}
    p=output/"readback.json"
    p.write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    from playwright.sync_api import sync_playwright
    captures={}
    # Preserve the last completed browser check, never the DOM, cookies or credentials.
    diagnostics={"classification":"V3_E32_GAMMA_BROWSER_DIAGNOSTIC_ONLY","run_id":rid,
                 "source_sha":SOURCE,"production_authorized":False,"viewports":{}}
    def checkpoint(width,height,stage,**facts):
        key=f"{width}x{height}"
        row=diagnostics["viewports"].setdefault(key,{})
        row.update(stage=stage,**facts)
        (output/"browser-diagnostics.json").write_text(json.dumps(diagnostics,sort_keys=True,indent=2)+"\n")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            for width,height in ((1920,1080),(1440,900)):
                ctx=browser.new_context(viewport={"width":width,"height":height},device_scale_factor=1,service_workers="block",accept_downloads=False)
                forwarded=[]; blocked=[]
                def fence(r):
                    req=r.request; u=urlsplit(req.url)
                    exact=u.path+("?"+u.query if u.query else "")
                    if req.method=="GET" and (u.scheme,u.netloc)==("http","127.0.0.1:18080") and exact in ("/","/api/v1/incident-catalog",route):
                        forwarded.append(exact);r.continue_()
                    else:
                        blocked.append(req.method);r.abort()
                ctx.route("**/*",fence)
                ctx.route_web_socket("**/*",lambda ws:ws.close())
                page=ctx.new_page()
                page.goto(ORIGIN+"/#operator-overview",wait_until="domcontentloaded")
                page.locator("#overview-persisted-refresh").click(timeout=15000)
                page.locator("#overview-persisted").select_option(rid,timeout=15000)
                page.locator("#overview-persisted-open").click(timeout=15000)
                checkpoint(width,height,"RUN_SELECTED")
                page.locator("#overview-content").wait_for(state="visible",timeout=20000)
                from playwright.sync_api import expect
                expect(page.locator("#overview-identity")).to_have_text(rid+" · "+inc,timeout=10000)
                checkpoint(width,height,"RUN_VISIBLE")
                expect(page.locator("#overview-evidence-count")).to_have_text("3",timeout=10000)
                # The signed operator page places Evidence in a closed details panel.
                evidence=page.locator("#overview-evidence li")
                expect(evidence).to_have_count(3,timeout=10000)
                expected_text={k+" · "+v for k,v in expected.items()}
                require({" ".join(t.split()) for t in evidence.all_text_contents()}==expected_text,"DOM evidence identity/hash")
                checkpoint(width,height,"EVIDENCE_DOM_MATCHED")
                details=page.locator("#overview-evidence").locator("xpath=parent::details")
                expect(details).to_have_count(1)
                if details.get_attribute("open") is None:
                    details.locator("summary").click()
                expect(evidence.first).to_be_visible(timeout=5000)
                dimensions=page.evaluate("({viewport:innerWidth,document:document.documentElement.scrollWidth})")
                checkpoint(width,height,"EVIDENCE_VISIBLE",widths=dimensions,
                           catalog_reads=forwarded.count("/api/v1/incident-catalog"),
                           context_reads=forwarded.count(route))
                require(route in forwarded and "/api/v1/incident-catalog" in forwarded,"native readback")
                require(dimensions["document"]<=dimensions["viewport"],"desktop horizontal overflow")
                page.locator("#overview-content").scroll_into_view_if_needed()
                png=page.screenshot(animations="disabled")
                require(png[:8]==b"\x89PNG\r\n\x1a\n" and int.from_bytes(png[16:20],"big")==width and int.from_bytes(png[20:24],"big")==height,"PNG viewport")
                name=f"gamma-e32-same-run-{width}x{height}.png"
                (output/name).write_bytes(png)
                captures[name]={"sha256":digest(png),"viewport":[width,height],"forwarded_get_count":len(forwarded),"blocked_requests":len(blocked)}
                checkpoint(width,height,"CAPTURED",capture_sha256=digest(png))
                ctx.close()
        finally:
            browser.close()
    receipt.update(browser_qualified=True,captures=captures)
    p.write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    print("GAMMA SAME RUN READBACK PASS",rid,"captures",len(captures))

if __name__=="__main__":
    try:
        require(len(sys.argv)==4,"fixed reader arguments")
        main(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
    except Exception as exc:
        # Keep original E32 action receipts and do not replay on UI failure.
        print("GAMMA SAME RUN READBACK FAILED",type(exc).__name__,file=sys.stderr)
        raise SystemExit(1) from None
