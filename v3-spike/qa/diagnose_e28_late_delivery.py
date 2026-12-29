"""E28 isolated diagnostic: real restored GAMMA HTTP, simulated Core/Twin context.
Default compares replay transports in real Chromium HD; --transport-only is not HD.
No product change, no measured recovery, no external service.
"""
import argparse
from contextlib import contextmanager, ExitStack
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from test_e28_hd_fixture_set import episode, WRAPPER
from check_autonomous_verify_hd import check_origin, open_episode, assert_verify_refusal
from http_demo import server

DENY = {"operational_decision": "DENY", "production_authorized": False}
STATES = ("#overview-autonomy-state", "#overview-memory-state")
CARDS = ("#overview-autonomy-cards", "#overview-memory-cases")


class ClosedBoundary(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_error(503)
    def do_POST(self):
        raise AssertionError("no mutation toward fixture boundary")


@contextmanager
def serving(http):
    with http:
        assert http.server_port not in (7770, 7777, 7790)
        thread = Thread(target=http.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{http.server_port}"
        finally:
            http.shutdown()
            thread.join(5)
            assert not thread.is_alive()


def fixture_context(report):
    v = report["verification"]
    original, comparison = v["original_run_id"], v["comparison_run_id"]
    incident = {original: "INC-CI-INGEST-" + "c"*32, comparison: "INC-CI-INGEST-" + "e"*32}
    items = [dict(run_id=rid, incident_id=inc, mode="DEMO", status="CREATED",
                  severity="P2", created_at="2026-01-01T10:00:00Z") for rid, inc in incident.items()]
    catalog = dict(DENY, classification="SYNTHETIC_GAMMA_INCIDENT_CATALOG", items=items,
                   bounded=True, limit=50, truncated=False, tenant_acl_qualified=False)
    def core(_port, _token, rid, **_kwargs):
        return {"classification":"SYNTHETIC_CANONICAL_RUN",
                "run":{"run_id":rid,"incident_id":incident[rid],"mode":"DEMO","status":"CREATED"},
                "production_authorized":False,"policy":"DENY","rca":"UNKNOWN","tenant_acl_qualified":False}
    def context(port, token, rid, *_args, **_kwargs):
        return core(port, token, rid), {"classification":"SYNTHETIC_LAB_CONTEXT",
            "run_id":rid,"root":"NODE-CI-ROOT","affected":[],"evidence":[],
            "production_authorized":False,"tenant_acl_qualified":False,"policy":"DENY","rca":"UNKNOWN"}
    return original, comparison, incident, catalog, core, context


@contextmanager
def fixtures():
    with TemporaryDirectory() as work, ExitStack() as stack:
        root = Path(work)
        pos, p = episode(root / "source-positive")
        neg, n = episode(root / "source-negative", negative=True)
        dest = root / "restored"
        dest.mkdir()
        clocks = runpy.run_path(WRAPPER)["fixtures"](pos, neg, p, n, dest)
        before = {c.path: c.path.read_bytes() for c in [pos, neg, *clocks]}
        original, comparison, incident, catalog, core, context = fixture_context(n)
        closed = ThreadingHTTPServer(("127.0.0.1", 0), ClosedBoundary)
        stack.enter_context(serving(closed))
        port = closed.server_port
        stack.enter_context(patch("http_demo.read_run", side_effect=core))
        stack.enter_context(patch("core_read.read_catalog", return_value=catalog))
        stack.enter_context(patch("http_demo.dynamic_context", side_effect=context))
        origins = [stack.enter_context(serving(server(
            core_config=(port, "a"*64, original), context_config=(port, port, "NODE-CI-ROOT", ""),
            enterprise_clock=clock))) for clock in clocks[1:3]]
        try:
            yield origins, original, comparison, incident
        finally:
            assert all(path.read_bytes() == raw for path, raw in before.items())


def endpoints(original):
    return [f"/api/v1/{name}?run_id={original}" for name in ("autonomous-progress", "resolution-memory")]


def validate_payload(path, status, raw, original, comparison):
    data = json.loads(raw)
    assert data["operational_decision"] == "DENY" and data["production_authorized"] is False
    if status == 503:
        assert data == dict(DENY, error="DISPATCH_UNVERIFIED")
    elif "/autonomous-progress?" in path:
        assert data["run_id"] == original and data["state"] == "NOT_RECOVERED"
        assert data["verification"]["comparison_run_id"] == comparison and data["learn"] is None
        assert data["action_authorized"] is False
    else:
        assert data["run_id"] == original and data["state"] == "NO_LOCAL_REFERENCE" and data["cases"] == []
        assert data["observed_evidence"] is False
    return sha256(raw).hexdigest()


def transport(api, origins, original, comparison, incident):
    for origin, expected in zip(origins, ((200,200), (503,200)), strict=True):
        page = api.get(origin+"/", max_redirects=0, timeout=10000)
        assert page.status == 200 and b"overview-autonomy-read" in page.body()
        page.dispose()
        guide = api.get(origin+"/operator-guide.js", max_redirects=0, timeout=10000)
        assert guide.status == 200
        guide.dispose()
        catalogue = api.get(origin+"/api/v1/incident-catalog", max_redirects=0, timeout=10000)
        assert catalogue.status == 200 and {r["run_id"] for r in catalogue.json()["items"]} == {original, comparison}
        catalogue.dispose()
        for rid in (original, comparison):
            context = api.get(origin+"/api/v1/incident-context/dynamic?run_id="+rid, max_redirects=0, timeout=10000)
            assert context.status == 200, context.text()
            data = context.json()
            assert data["core"]["run"]["incident_id"] == incident[rid] and data["production_authorized"] is False
            context.dispose()
        for path, status in zip(endpoints(original), expected, strict=True):
            r = api.get(origin+path, max_redirects=0, timeout=10000)
            assert r.status == status and r.url == origin+path
            print("HTTP_FIXTURE", path, status, validate_payload(path, status, r.body(), original, comparison), flush=True)
            r.dispose()


# Observe native promises without substituting a response or reading a 503 body.
# 503 is deliberately not parsed by the GAMMA handler; JS fetch resolution is observed.
JS_TRACE = """paths => {
 const records = window.__e28Trace = [];
 const nativeFetch = window.fetch, nativeJson = Response.prototype.json;
 const tracked = new WeakMap();
 window.fetch = function(...args) {
   const url = new URL(args[0] instanceof Request ? args[0].url : args[0], location.href);
   const p = nativeFetch.apply(this,args);
   if (url.origin === location.origin && paths.includes(url.pathname+url.search)) {
     const key = url.pathname+url.search;
     records.push([key,"fetch"]);
     p.then(r => { tracked.set(r,key); records.push([key,"resolved",r.status]); },
            () => records.push([key,"rejected"]));
   }
   return p;
 };
 Response.prototype.json = function(...args) {
   const p = nativeJson.apply(this,args), key = tracked.get(this);
   if (key) p.then(() => records.push([key,"json"]), () => records.push([key,"json_failed"]));
   return p;
 };
}"""


def replay(page, original, comparison, incident, expected, mode):
    paths = endpoints(original)
    targets = dict(zip(paths, expected, strict=True))
    origin = urlsplit(page.url)
    held, events = {}, {p:[] for p in paths}

    def key(url):
        parsed = urlsplit(url)
        path = parsed.path+"?"+parsed.query
        return path if (parsed.scheme, parsed.netloc)==(origin.scheme,origin.netloc) and path in targets else None

    def event_request(name, req):
        path = key(req.url)
        if path is not None:
            assert req.method == "GET"
            events[path].append([name, req.failure] if name=="requestfailed" else [name])

    def event_response(res):
        path = key(res.url)
        if path is not None:
            assert res.request.method == "GET"
            events[path].append(["response", res.status])

    def hold(route):
        path = key(route.request.url)
        assert route.request.method == "GET" and path in targets and path not in held
        r = route.fetch(max_redirects=0, timeout=10000)
        assert r.url == route.request.url and r.status == targets[path]
        # Do not pre-read the body on the historical response-only path.
        # This leaves its original transport behavior intact.
        raw = r.body() if mode=="explicit-body" else None
        held[path] = (route,r,raw)
        events[path].append(["upstream",r.status])
        if raw is not None:
            events[path].append(["upstream_sha256",validate_payload(path,r.status,raw,original,comparison)])

    # Fresh refusal uses the already successful existing helper before replay.
    if expected[0]==503:
        assert_verify_refusal(page, original)
    open_episode(page, original)
    page.evaluate(JS_TRACE, paths)
    page.on("response", event_response)
    page.on("requestfinished", lambda req: event_request("requestfinished",req))
    page.on("requestfailed", lambda req: event_request("requestfailed",req))
    page.route(lambda url: key(url) is not None, hold)
    try:
        for path, tab, button in zip(paths, ("3","4"), ("#overview-autonomy-read","#overview-memory-read"), strict=True):
            page.locator(f'.gamma-journey [data-ux="{tab}"]').click()
            with page.expect_event("request", lambda req: key(req.url)==path and req.method=="GET"):
                page.locator(button).click()
        open_episode(page, comparison)
        expect(page.locator("#overview-identity")).to_contain_text(incident[comparison])
        open_episode(page, original)
        expect(page.locator("#overview-identity")).to_contain_text(incident[original])
        assert set(held)==set(paths)
        before = [page.locator(s).text_content() for s in STATES]
        # Keep the existing requestfinished requirement, including both genuine replies.
        for path in paths:
            route,r,raw = held[path]
            events[path].append(["fulfill_start",mode])
            with page.expect_event("requestfinished", lambda req: key(req.url)==path and req==route.request,
                                   timeout=30000):
                if mode=="response-only":
                    route.fulfill(response=r)
                else:
                    route.fulfill(response=r,body=raw)
                events[path].append(["fulfill_returned"])
            if raw is None:
                events[path].append(["upstream_sha256",validate_payload(path,r.status,r.body(),original,comparison)])
        for path,status in targets.items():
            assert ["response",status] in events[path] and ["requestfinished"] in events[path]
            assert not any(e[0]=="requestfailed" for e in events[path])
        page.wait_for_function("""targets => targets.every(([p,s]) =>
          window.__e28Trace.some(r=>r[0]===p&&r[1]==="resolved"&&r[2]===s)
          && (s===503||window.__e28Trace.some(r=>r[0]===p&&r[1]==="json")))""", arg=list(targets.items()))
        page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        assert [page.locator(s).text_content() for s in STATES]==before
        expect(page.locator("#overview-identity")).to_contain_text(original)
        for selector in CARDS:
            expect(page.locator(selector)).to_be_hidden()
            expect(page.locator(f"{selector} > *")).to_have_count(0)
    finally:
        print("REPLAY_TRACE",json.dumps({"mode":mode,"expected":expected,"events":events,
              "js":page.evaluate("window.__e28Trace")},sort_keys=True),flush=True)
        # Page is closed immediately by check_origin; never retry a held GET.
        for _,r,_ in held.values():
            r.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport-only",action="store_true")
    parser.add_argument("--mode",choices=("compare","response-only","explicit-body"),default="compare")
    args = parser.parse_args()
    with fixtures() as (origins,original,comparison,incident), sync_playwright() as pw:
        api = pw.request.new_context()
        try:
            transport(api,origins,original,comparison,incident)
        finally:
            api.dispose()
        if args.transport_only:
            print("FIXTURE_HTTP_PASS; CHROMIUM_NOT_RUN")
            return
        browser = pw.chromium.launch()
        outcomes = []
        try:
            modes = ("response-only","explicit-body") if args.mode=="compare" else (args.mode,)
            for mode in modes:
                for origin,expected in zip(origins,((200,200),(503,200)),strict=True):
                    try:
                        check_origin(browser,origin,lambda page: replay(page,original,comparison,incident,expected,mode))
                    except Exception as exc:
                        outcomes.append([mode,expected,"FAIL",str(exc)])
                    else:
                        outcomes.append([mode,expected,"PASS"])
        finally:
            browser.close()
        print("MATRIX",json.dumps(outcomes),flush=True)
        assert all(row[2]=="PASS" for row in outcomes), "diagnostic failure; no gate weakened"


if __name__=="__main__":
    main()
