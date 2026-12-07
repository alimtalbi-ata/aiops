"""Native GLPI ticket screenshot, fresh synthetic CI fixture only."""
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

PNG_SIGNATURE=bytes.fromhex("89504e470d0a1a0a")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def main():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and
            os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.getuid()!=0,
            "disposable nonroot CI required")
    root=Path(os.environ["RUNNER_TEMP"])/"glpi-proof"
    e12=sys.argv[1:]==["--e12"]
    historical=sys.argv[1:]==["--historical"]
    publication=sys.argv[1:]==["--publication"]
    require(e12 or historical or publication or not sys.argv[1:],"unsupported mode")
    if e12:
        require(os.getenv("GITHUB_REF_NAME")=="v3-spike/po-shared-runtime-20261204","E12 branch")
        proof=json.loads((root/"e12-receipt.json").read_text())
        require(proof["classification"]=="V3_GLPI_SAME_LAB_MODELED_QUEUE_READBACK" and proof["result"]=="PASS"
                and proof["source_sha"]==os.environ["GITHUB_SHA"] and proof["production_authorized"] is False
                and len(proof["tickets"])==16 and len(proof["families"])==7,"E12 receipt")
    elif historical:
        proof=json.loads((root/"historical-receipt.json").read_text())
        require(os.getenv("GITHUB_REF_NAME")=="v3-spike/po-shared-runtime-20261204"
                and proof["classification"]=="V3_GLPI_NATIVE_HISTORICAL_MEASURED_READBACK"
                and proof["result"]=="PASS" and proof["source_sha"]==os.environ["GITHUB_SHA"]
                and proof["historical_only"] is True and proof["live_runtime_bound"] is False
                and proof["production_authorized"] is False and len(proof["tickets"])==6,"historical receipt")
    else:
        proof=json.loads((root/"receipt.json").read_text())
    if not e12 and not historical:
        require(proof["classification"]=="V3_NATIVE_GLPI_CANONICAL_PREVIEW_ONLY" and proof["result"]=="PASS" and
                proof["source_sha"]==os.environ["GITHUB_SHA"] and proof["posted"] is False,"native receipt")
        tid=proof["ticket_id"]
        rid=proof["run_id"]
        dynamic=proof.get("dynamic_ingestion_bound") is True
        require(type(tid) is int and tid>0 and ((not dynamic and rid=="RUN-CI-CONTEXT") or
                (dynamic and re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
                 and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",proof["incident_id"]))),"synthetic fixture")
        require(proof["production_authorized"] is False and proof["glpi_readback_unchanged"] is True,"readback fence")
        if publication:
            pub=json.loads((root/"publication.json").read_text())
            require(dynamic and pub["classification"]=="V3_NATIVE_GLPI_PRIVATE_LAB_FOLLOWUP"
                    and pub["result"]=="PASS" and pub["created"] is True and pub["private"] is True
                    and pub["production_authorized"] is False and pub["source_sha"]==proof["source_sha"]
                    and (pub["run_id"],pub["incident_id"],pub["ticket_id"])==(rid,proof["incident_id"],tid)
                    and pub["marker"]==f"AIOPS-V3-SYNTHETIC:{tid}:{proof['followup_id']}", "native publication binding")
    port=int(os.environ["GLPI_LAB_PORT"])
    require(1024<=port<=65535 and port not in (7770,7777,7790),"loopback port")
    origin=f"http://127.0.0.1:{port}"
    host=urlsplit(origin).netloc
    denied=[]
    forwarded_read_phase_writes=[]
    phase="login"
    captures={}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                                    locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
            def fence(route):
                req=route.request
                u=urlsplit(req.url)
                login_post=(phase=="login" and req.method=="POST" and u.path in ("/front/login.php","/index.php","/"))
                if (u.scheme,u.netloc)==("http",host) and (req.method in ("GET","HEAD") or login_post):
                    if phase=="read" and req.method not in ("GET","HEAD"):
                        forwarded_read_phase_writes.append(req.method)
                        route.abort()
                        return
                    route.continue_()
                else:
                    denied.append({"method":req.method,"local":u.netloc==host,"phase":phase})
                    route.abort()
            ctx.route("**/*",fence)
            ctx.route_web_socket("**/*",lambda ws:ws.close())
            page=ctx.new_page()
            page.goto(origin+"/",wait_until="domcontentloaded")
            # Existing fixture administrator; never used outside the empty disposable LAB.
            form=page.locator("form").filter(has=page.locator('input[type="password"]:visible')).first
            form.locator('input[type="text"]:visible,input[autocomplete="username"]:visible').first.fill("glpi")
            form.locator('input[type="password"]:visible').first.fill("glpi")
            form.locator('button[type="submit"],input[type="submit"]').first.click()
            page.wait_for_url(lambda u: "/front/central.php" in u or "/front/helpdesk.public.php" in u,timeout=30000)
            phase="read"
            if e12:
                response=page.goto(origin+"/front/ticket.php",wait_until="domcontentloaded")
                require(response is not None and response.ok and urlsplit(page.url).netloc==host,"native queue navigation")
                # Pagination can limit the first page; REST has already verified the complete 16-ticket inventory.
                runs=[r["run_id"] for r in proof["tickets"]]
                page.wait_for_function("runs => runs.filter(r=>document.body.innerText.includes(r)).length>=3",arg=runs,timeout=30000)
                visible_runs=[rid for rid in runs if rid in page.locator("body").inner_text()]
                captures["glpi-queue.png"]=page.screenshot(animations="disabled")
                # Capture a representative native detail for each of the seven actual catalog families.
                by_family={}
                for item in proof["tickets"]:
                    by_family.setdefault(item["family"],item)
                for family,item in sorted(by_family.items()):
                    require(re.fullmatch(r"[a-z]+",family) and type(item["ticket_id"]) is int and item["ticket_id"]>0
                            and re.fullmatch(r"RUN-[A-F0-9]{16}",item["run_id"]),"E12 ticket scope")
                    response=page.goto(origin+f"/front/ticket.form.php?id={item['ticket_id']}",wait_until="domcontentloaded")
                    require(response is not None and response.ok and urlsplit(page.url).netloc==host,"native case navigation")
                    for value in (item["run_id"],item["incident_id"],item["scenario_id"],"Operational decision: DENY"):
                        page.wait_for_function("value => document.body.innerText.includes(value)",arg=value,timeout=30000)
                    captures["glpi-"+family+".png"]=page.screenshot(animations="disabled")
                require(not forwarded_read_phase_writes,"read-phase write forwarding forbidden")
            elif historical:
                for item in proof["tickets"]:
                    require(re.fullmatch(r"RUN-[A-F0-9]{16}",item["run_id"]) and type(item["ticket_id"]) is int and item["ticket_id"]>0,"historical ticket identity")
                    response=page.goto(origin+f"/front/ticket.form.php?id={item['ticket_id']}",wait_until="domcontentloaded")
                    require(response is not None and response.ok and urlsplit(page.url).netloc==host,"native historical navigation")
                    for value in (item["run_id"],item["incident_id"],item["verdict"],"HISTORICAL MEASURED LAB","Operational decision: DENY"):
                        page.wait_for_function("value => document.body.innerText.includes(value)",arg=value,timeout=30000)
                    captures["glpi-history-"+item["run_id"]+".png"]=page.screenshot(animations="disabled")
                require(not forwarded_read_phase_writes,"read-only history")
            else:
                response=page.goto(origin+f"/front/ticket.form.php?id={tid}",wait_until="domcontentloaded")
                require(response is not None and response.ok and urlsplit(page.url).netloc==host,"ticket navigation")
                page.wait_for_function("rid => document.body.innerText.includes(rid)",arg=rid,timeout=30000)
                if dynamic:
                    page.wait_for_function("iid => document.body.innerText.includes(iid)",arg=proof["incident_id"],timeout=30000)
                    page.wait_for_function("() => document.body.innerText.includes('Operational decision: DENY')",timeout=30000)
                page.wait_for_function("() => document.body.innerText.includes('@copilot incident')",timeout=30000)
                if publication:
                    marker=page.get_by_text(pub["marker"],exact=False).first
                    marker.wait_for(state="visible",timeout=30000)
                    for evidence in proof["evidence_refs"]:
                        page.get_by_text(evidence["evidence_id"],exact=False).first.wait_for(state="visible",timeout=30000)
                        page.get_by_text(evidence["payload_hash"],exact=False).first.wait_for(state="visible",timeout=30000)
                    marker.scroll_into_view_if_needed()
                    require(marker.is_visible(),"published followup visible")
                # Native GLPI may attempt background POSTs. All are aborted by the fence;
                # the independent post-capture readback must still match exactly.
                require(not forwarded_read_phase_writes,"read-phase write forwarding forbidden")
                png=page.screenshot(animations="disabled")
                require(png.startswith(PNG_SIGNATURE),"invalid PNG")
        finally:
            browser.close()
    if e12:
        out=root/"e12-capture"
        out.mkdir(exist_ok=False)
        digests={}
        for name,png in captures.items():
            require(png.startswith(PNG_SIGNATURE),"invalid PNG")
            (out/name).write_bytes(png)
            digests[name]=hashlib.sha256(png).hexdigest()
        require(len(set(digests.values()))==len(digests)==8,"distinct native captures")
        (out/"receipt.json").write_text(json.dumps({"classification":"V3_NATIVE_GLPI_E12_QUEUE_CAPTURE",
           "result":"CAPTURED_PENDING_READBACK","source_sha":proof["source_sha"],"visible_queue_runs":visible_runs,
           "ticket_count":16,"families":proof["families"],"captures":digests,"viewport":[1920,1080],
           "blocked_requests":len(denied),"business_writes_forwarded":0,"production_authorized":False},sort_keys=True)+"\n")
        return
    if historical:
        out=root/"historical-capture"
        out.mkdir(exist_ok=False)
        digests={}
        for name,png in captures.items():
            require(png.startswith(PNG_SIGNATURE),"invalid PNG")
            (out/name).write_bytes(png)
            digests[name]=hashlib.sha256(png).hexdigest()
        require(len(set(digests.values()))==len(digests)==6,"distinct historical captures")
        (out/"receipt.json").write_text(json.dumps({"classification":"V3_NATIVE_GLPI_MEASURED_HISTORY_CAPTURE",
            "source_sha":proof["source_sha"],"historical_source_sha":proof["historical_source_sha"],
            **({k:proof[k] for k in ("report_sha256","restart_sha256","binding_sha256","service_ids")} if proof.get("same_campaign_runtime_verified") else {"archive_sha256":proof["archive_sha256"]}),
            "same_campaign_runtime_verified":proof.get("same_campaign_runtime_verified",False),
            "result":"CAPTURED_PENDING_READBACK","captures":digests,"viewport":[1920,1080],
            "historical_only":True,"live_runtime_bound":False,"business_writes_forwarded":0,"production_authorized":False},sort_keys=True)+"\n")
        return
    if publication:
        out=root/"publication-capture"
        out.mkdir(exist_ok=False)
        (out/"glpi-private-followup.png").write_bytes(png)
        (out/"receipt.json").write_text(json.dumps({"classification":"V3_NATIVE_GLPI_PRIVATE_FOLLOWUP_CAPTURE",
            "result":"CAPTURED_PENDING_READBACK","source_sha":proof["source_sha"],"run_id":rid,
            "incident_id":proof["incident_id"],"ticket_id":tid,"followup_id":pub["followup_id"],
            "marker":pub["marker"],"evidence_refs":proof["evidence_refs"],"viewport":[1920,1080],
            "capture_sha256":hashlib.sha256(png).hexdigest(),"business_writes_forwarded":0,
            "production_authorized":False},sort_keys=True)+"\n")
        return
    out=root/"capture"
    out.mkdir(exist_ok=False)
    (out/"glpi-ticket.png").write_bytes(png)
    (out/"receipt.json").write_text(json.dumps({"classification":"V3_NATIVE_GLPI_TICKET_CAPTURE",
       "result":"CAPTURED_PENDING_READBACK","source_sha":proof["source_sha"],"run_id":proof["run_id"],"ticket_id":tid,
       "followup_id":proof["followup_id"],"incident_id":proof["incident_id"],"dynamic_ingestion_bound":dynamic,"viewport":[1920,1080],"capture_sha256":hashlib.sha256(png).hexdigest(),
       "blocked_requests":len(denied),"blocked_local_nonread_requests":sum(x["local"] and x["method"] not in ("GET","HEAD") for x in denied),"business_writes_forwarded":0,"production_authorized":False},sort_keys=True)+"\n")


if __name__=="__main__":
    main()
