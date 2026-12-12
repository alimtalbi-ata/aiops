"""Capture the native GAMMA historical dossier against a verified single Run.

Trusted LAB host only. Does not launch a server, reconstruct history, call
models, or mutate the journal. Caller must admit the actual signed image and
mount an existing exported history read-only before invoking this adapter.
"""
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

SOURCE="d482ff8405a3acca208f6e854a6483528a4c061a"
ORIGIN="http://127.0.0.1:18080"
VIEWPORT={"width":1920,"height":1080}

def require(ok):
    if not ok:raise ValueError("unverified_storage_history_capture")

def pins(receipt):
    require(type(receipt) is dict and receipt.get("classification")=="V3_STORAGE_SIGNED_PERSISTED_REVIEW_ONLY"
            and receipt.get("source_sha")==SOURCE and receipt.get("journal_result")==receipt.get("history_export_result")=="PASS"
            and receipt.get("model_pair_result") in ("PASS","INCOMPLETE")
            and receipt.get("review_state") in ("MODELED_ALERT_REVIEWED","DISPUTED","UNKNOWN")
            and receipt.get("historical_only") is True
            and receipt.get("root_cause")=="UNKNOWN" and receipt.get("operational_decision")=="DENY"
            and all(receipt.get(k) is False for k in ("physical_io_verified","production_authorized","action_authorized","live_freshness_attested")))
    rid=receipt["run_id"];ref=receipt["evidence_ref"]
    require(type(rid) is str and re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
            and type(ref) is dict and ref.get("run_id")==rid
            and re.fullmatch(r"EVD-[A-F0-9]{16}",ref["evidence_id"])
            and all(type(h) is str and re.fullmatch(r"[a-f0-9]{64}",h) for h in
                    (ref["payload_hash"],receipt["record_sha256"],receipt["topology_sha256"])))
    calls=receipt["invocations"]
    require(type(calls) is list and [c["role"] for c in calls] in ([],["ANALYST"],["ANALYST","CRITIC"]))
    if receipt["model_pair_result"]=="PASS":
        require(len(calls)==2 and all(c["status"]=="VALIDATED" for c in calls)
                and receipt["review_state"] in ("MODELED_ALERT_REVIEWED","DISPUTED"))
    return rid,ref

def capture(receipt,destination):
    from playwright.sync_api import sync_playwright
    rid,ref=pins(receipt)
    dest=Path(destination)
    require(dest.is_absolute() and dest.is_dir() and dest.resolve()==dest
            and not (dest/"gamma-storage-history.png").exists()
            and not (dest/"gamma-storage-history-capture.json").exists())
    path="/storage/history?run_id="+rid
    url=ORIGIN+path
    blocked=[];writes=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            ctx=browser.new_context(viewport=VIEWPORT,device_scale_factor=1,locale="en-US",
                                    timezone_id="UTC",service_workers="block",accept_downloads=False)
            def fence(route):
                q=route.request
                same=urlsplit(q.url).scheme=="http" and urlsplit(q.url).netloc=="127.0.0.1:18080"
                if same and q.method not in ("GET","HEAD"):writes.append(q.method)
                if q.url==url and q.method in ("GET","HEAD"):route.continue_()
                else:blocked.append(q.method);route.abort()
            ctx.route("**/*",fence)
            ctx.route_web_socket("**/*",lambda ws:ws.close())
            page=ctx.new_page()
            resp=page.goto(url,wait_until="domcontentloaded",timeout=30000)
            require(resp is not None and resp.status==200 and resp.headers.get("cache-control")=="no-store" and page.url==url)
            for value in ("Recorded incident dossier",rid,receipt["incident_id"],"1800 s","RPO 300 s",
                          receipt["review_state"],receipt["reason"],"Operational DENY","Root cause UNKNOWN",
                          "Historical only","NODE-CI-ENT-APP-PAY",ref["evidence_id"],ref["payload_hash"],
                          receipt["record_sha256"],receipt["topology_sha256"]):
                require(page.get_by_text(value,exact=False).count()>0)
            rows=page.locator("tbody tr")
            require(rows.count()==len(receipt["invocations"]))
            for i,c in enumerate(receipt["invocations"]):
                row=rows.nth(i).inner_text()
                for value in (c["role"],c["model"],c["status"],str(c["total_tokens"]) if c["total_tokens"] is not None else "Unavailable"):
                    require(value in row)
            require(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            # Capture full dossier without clipping provenance below the desktop fold.
            png=page.screenshot(animations="disabled",full_page=True)
            require(not writes and png[:8]==b"\x89PNG\r\n\x1a\n")
        finally:browser.close()
    width=int.from_bytes(png[16:20],"big");height=int.from_bytes(png[20:24],"big")
    require(width==1920 and 1080<=height<=3000)
    with (dest/"gamma-storage-history.png").open("xb") as f:f.write(png)
    result={"classification":"V3_GAMMA_STORAGE_HISTORY_NATIVE_CAPTURE_ONLY","source_sha":SOURCE,
            "run_id":rid,"record_sha256":receipt["record_sha256"],"review_state":receipt["review_state"],
            "model_pair_result":receipt["model_pair_result"],"png_sha256":hashlib.sha256(png).hexdigest(),
            "width":width,"height":height,"viewport":VIEWPORT,"blocked_requests":len(blocked),
            "same_origin_write_attempts":len(writes),"historical_only":True,
            "model_inference_performed":False,"production_authorized":False,"action_authorized":False}
    with (dest/"gamma-storage-history-capture.json").open("x") as f:json.dump(result,f,sort_keys=True)
    return result
