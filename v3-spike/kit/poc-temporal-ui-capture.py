"""Capture an existing synthetic boundary workflow, without submitting work."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def capture(origin, receipt_path, output):
    require(os.environ.get("GITHUB_ACTIONS") == "true" and
            os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and os.getuid() != 0,
            "disposable nonroot CI only")
    url = urlsplit(origin)
    require(url.scheme == "http" and url.hostname == "127.0.0.1" and
            url.port not in (None, 7770, 7777, 7790) and
            origin == f"http://127.0.0.1:{url.port}", "dedicated loopback only")
    source = os.environ.get("GITHUB_SHA", "")
    require(re.fullmatch(r"[a-f0-9]{40}", source), "source SHA required")
    raw = receipt_path.read_bytes()
    r = json.loads(raw)
    wid, rid = r["workflow_id"], r["temporal_run_id"]
    require(r["classification"] == "V3_TEMPORAL_UI_READBACK" and r["result"] == "PASS"
            and r["production_authorized"] is False and r["core_business_state"] == "BLOCKED"
            and re.fullmatch(r"RUN-[A-F0-9]{16}", wid)
            and re.fullmatch(r"[a-f0-9-]{36}", rid), "synthetic boundary receipt required")
    prefix = f"/api/v1/namespaces/default/workflows/{wid}"

    def get(path):
        conn = http.client.HTTPConnection("127.0.0.1", url.port, timeout=10)
        try:
            conn.request("GET", path)
            response = conn.getresponse()
            data = response.read(8388609)
            require(response.status == 200 and len(data) <= 8388608, "readback failed")
            return json.loads(data)
        finally:
            conn.close()

    def verify():
        info = get(prefix)["workflowExecutionInfo"]
        require(info["execution"]["workflowId"] == wid and info["execution"]["runId"] == rid and
                info["type"]["name"] == "V3BoundaryWorkflow" and
                info["status"] in ("WORKFLOW_EXECUTION_STATUS_COMPLETED", "Completed"), "wrong workflow")
        try:
            data = get(prefix + "/history?execution.runId=" + rid)
        except ValueError:
            data = get(prefix + "/executions/" + rid + "/history")
        types = [e["eventType"] for e in data["history"]["events"]]
        require(not data.get("nextPageToken") and len(types) == r["history_events"] and
                digest(json.dumps(types).encode()) == r["event_type_sha256"], "history differs")

    require(output.is_dir() and not output.is_symlink() and not any(output.iterdir()), "fresh output required")
    verify()
    from playwright.sync_api import sync_playwright
    blocked = []
    same_origin_writes = []
    allowed_origin = (url.scheme, url.netloc)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            context = browser.new_context(viewport={"width": 1920, "height": 1080},
                                          device_scale_factor=1, service_workers="block", accept_downloads=False,
                                          locale="en-US", timezone_id="UTC")
            def fence(route):
                request = route.request
                target = urlsplit(request.url)
                local = (target.scheme, target.netloc) == allowed_origin
                if request.method not in ("GET", "HEAD") or not local:
                    entry = {"method":request.method,"scope":"LOCAL" if local else "OFF_ORIGIN",
                             "path":target.path[:160] if local else None}
                    blocked.append(entry)
                    if local and request.method not in ("GET", "HEAD"):
                        same_origin_writes.append(entry)
                    route.abort()
                else:
                    route.continue_()
            context.route("**/*", fence)
            def deny_socket(ws):
                blocked.append({"method":"WEBSOCKET","scope":"BLOCKED","path":None})
                ws.close()
            context.route_web_socket("**/*", deny_socket)
            page = context.new_page()
            path = f"/namespaces/default/workflows/{wid}/{rid}/history"
            response = page.goto(origin + path, wait_until="domcontentloaded", timeout=30000)
            require(response is not None and response.ok and urlsplit(page.url).path == path, "wrong console page")
            page.wait_for_function("wid => {const t=document.body.innerText; return t.includes(wid) && /workflow[ _-]*execution[ _-]*completed/i.test(t)}", arg=wid, timeout=30000)
            png = page.screenshot(animations="disabled")
            require(png.startswith(b"\x89PNG\r\n\x1a\n"), "invalid PNG signature")
            # Denied background traffic is not transmitted; retain its count.
            # Do not qualify any unexpected local mutation attempt.
            (output.parent / "browser-fence.json").write_text(json.dumps({
                "classification":"V3_TEMPORAL_BROWSER_FENCE",
                "blocked_count":len(blocked),"blocked":blocked[:50],
                "same_origin_write_attempts":len(same_origin_writes),
                "forwarded_nonread_requests":0,"production_authorized":False
            },sort_keys=True,indent=2)+"\n")
            require(not same_origin_writes, "local nonread request attempted and blocked")
        finally:
            browser.close()
    verify()
    (output / "temporal-history.png").write_bytes(png)
    out = {"classification": "V3_TEMPORAL_BOUNDARY_CONSOLE_CAPTURE", "result": "PASS",
           "source_sha": source, "workflow_id": wid, "temporal_run_id": rid,
           "receipt_sha256": digest(raw), "capture_sha256": digest(png), "viewport": [1920, 1080],
           "core_business_state": "BLOCKED", "runtime_qualified": False, "production_authorized": False,
           "blocked_background_requests":len(blocked),"same_origin_write_attempts":len(same_origin_writes),
           "forwarded_nonread_requests":0,"browser_scope":"FENCED_READ_ONLY"}
    (output / "receipt.json").write_text(json.dumps(out, sort_keys=True) + "\n")


if __name__ == "__main__":
    capture(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
