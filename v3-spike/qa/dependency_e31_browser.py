"""Read the actual persisted E31 reviews in GAMMA without allowing inference."""
import hashlib,json,os,socket,subprocess,sys
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from multidomain_capacity_ai import gamma,product_ports
from model_attestation import SPECS
from enterprise_context import digest
from dependency_real_ai import require
from capacity_learn_browser import visit_operator_stage

def qualify(archive,review,out):
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("V3_ROOT")=="/tmp/aiops-v3-ci","disposable CI LAB required")
    sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    require(sha==os.environ.get("GITHUB_SHA")==archive["source_sha"]==review["source_sha"],"source mismatch")
    require(review["archive_report_sha256"]==digest(archive) and len(archive["cases"])==len(review["reviews"])==4,"review scope")
    ports=(18134,18135);product=product_ports()
    require(not set(ports)&set(product.values()),"provider port collision")
    for p in ports:
        with socket.socket() as sock:
            sock.settimeout(.5)
            require(sock.connect_ex(("127.0.0.1",p))!=0,"provider still reachable")
    providers={role:{"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":spec[0]}
               for role,port,spec in zip(("analyst","critic"),ports,SPECS)}
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    views=[];blocked=[];requests=[]
    with gamma(providers,product) as (clock,call,origin):
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            try:
                page=browser.new_page(viewport={"width":1920,"height":1080},service_workers="block")
                def fence(route):
                    req=route.request
                    if req.url.startswith(origin+"/") and (req.method=="GET" or
                       (req.method=="POST" and req.url==origin+"/api/v1/dependency/ai-readback")):
                        if req.method=="POST":requests.append(req.post_data_json)
                        route.continue_()
                    else:blocked.append([req.method,req.url]);route.abort()
                page.route("**/*",fence)
                page.goto(origin+"/")
                page.locator("#overview-persisted-refresh").click()
                expect(page.locator("#overview-persisted-status")).to_contain_text("persisted DEMO runs",timeout=30000)
                selected=page.locator("#overview-persisted")
                for i,(case,saved) in enumerate(zip(archive["cases"],review["reviews"])):
                    rid=case["run_id"];assessment=saved["assessment"]
                    require(assessment["run_id"]==rid and assessment["receipt_sha256"]==case["verify"]["receipt_sha256"],"wrong review binding")
                    visit_operator_stage(page, 0, "#overview-persisted")
                    previous=selected.input_value()
                    selected.select_option(rid)
                    if previous!=rid:
                        expect(page.locator("#overview-dependency-result")).to_be_empty()
                        expect(page.locator("#overview-dependency-replay")).to_be_disabled()
                    page.locator("#overview-persisted-open").click()
                    expect(page.locator("#overview-identity")).to_contain_text(rid)
                    visit_operator_stage(page, 3, "#overview-component-read")
                    page.locator("#overview-component-read").click()
                    expect(page.locator("#overview-component-state")).to_contain_text("Verified component archive / DENY",timeout=30000)
                    expect(page.locator("#overview-component-result")).to_contain_text(case["verify"]["component_verdict"])
                    with page.expect_response(lambda r:r.url==origin+"/api/v1/dependency/ai-readback") as response:
                        page.locator("#overview-dependency-replay").click()
                    require(response.value.ok and response.value.json()==saved,"browser receipt differs from persisted review")
                    expect(page.locator("#overview-dependency-state")).to_contain_text("Persisted advisory review / DENY",timeout=30000)
                    cards=page.locator("#overview-dependency-result")
                    expect(cards).to_contain_text(assessment["state"])
                    expect(cards).to_contain_text(saved["review_id"])
                    expect(cards).to_contain_text("Root cause UNKNOWN")
                    expect(cards).to_contain_text("Worker not verified")
                    for invocation in assessment["invocations"]:
                        expect(cards).to_contain_text(invocation["model"])
                        expect(cards).to_contain_text(invocation["status"])
                    require(requests[-1]=={"run_id":rid},"readback did not use selected Run")
                    page.locator("#overview-component-panel").scroll_into_view_if_needed()
                    shot=out/("e31-"+rid+".png")
                    page.screenshot(path=str(shot),animations="disabled")
                    views.append({"run_id":rid,"review_id":saved["review_id"],"state":assessment["state"],
                                  "component_verdict":assessment["component_verdict"],"receipt_sha256":saved["receipt_sha256"],
                                  "screenshot":shot.name,"screenshot_sha256":hashlib.sha256(shot.read_bytes()).hexdigest()})
                require(len(requests)==4 and not blocked,"unexpected browser request")
            finally:browser.close()
    require(len({v["screenshot_sha256"] for v in views})==4,"duplicate captures")
    return {"classification":"V3_E31_BROWSER_READBACK","source_sha":sha,"result":"PASS_READBACK_ONLY",
            "views":views,"inference_performed":False,"worker_submissions":0,"production_authorized":False}

if __name__=="__main__":
    require(len(sys.argv)==4,"expected archive, review and screenshot directory")
    with open(sys.argv[1]) as f:archive=json.load(f)
    with open(sys.argv[2]) as f:review=json.load(f)
    print(json.dumps(qualify(archive,review,sys.argv[3]),sort_keys=True))
