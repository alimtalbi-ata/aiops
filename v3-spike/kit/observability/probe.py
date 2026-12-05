"""Read existing LAB metrics and capture actual consoles, never submit incidents."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from playwright.sync_api import sync_playwright, expect


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def origin(raw):
    u = urlsplit(raw)
    require(u.scheme == "http" and u.hostname == "127.0.0.1" and
            u.port not in (None, 7770, 7777, 7790) and
            raw == f"http://127.0.0.1:{u.port}", "dedicated loopback required")
    return raw


def run(prom, grafana, expected, out):
    require(os.environ.get("GITHUB_ACTIONS") == "true" and
            os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and os.getuid() != 0,
            "disposable rootless CI only")
    sha = os.environ["GITHUB_SHA"]
    require(re.fullmatch(r"[a-f0-9]{40}", sha), "source SHA")
    password = os.environ["V3_GRAFANA_PASSWORD"]
    auth = "Basic " + base64.b64encode(("admin:" + password).encode()).decode()
    jobs = {"v3-core", "v3-twin", "v3-evidence", "v3-policy", "v3-worker"}
    def get(base, path, headers=None):
        with urlopen(Request(base + path, headers=headers or {}), timeout=10) as response:
            require(urlsplit(response.geturl()).netloc == urlsplit(base).netloc, "redirect")
            return json.loads(response.read(4 * 1024 * 1024))
    def query(base, prefix, expr, headers=None):
        doc = get(base, prefix + "?" + urlencode({"query": expr}), headers)
        require(doc["status"] == "success" and doc["data"]["resultType"] == "vector", "query")
        return doc["data"]["result"]
    def collect(base, prefix, headers=None):
        values = {}
        for metric, spec in expected.items():
            series = query(base, prefix, metric + '{job="' + spec["job"] + '"}', headers)
            require(len(series) == 1, "missing or duplicate metric " + metric)
            value = float(series[0]["value"][1])
            require(value == spec["value"], "canonical count mismatch " + metric)
            values[metric] = value
        return values
    for attempt in range(60):
        try:
            targets = get(prom, "/api/v1/targets")["data"]["activeTargets"]
            require(len(targets) == 5 and {x["labels"]["job"] for x in targets} == jobs
                    and all(x["health"] == "up" and not x["lastError"] for x in targets), "scrapes not ready")
            values = collect(prom, "/api/v1/query")
            ds = get(grafana, "/api/datasources/uid/v3-lab-prometheus", {"Authorization": auth})
            require(ds["url"] == "http://prometheus:9090" and ds["type"] == "prometheus", "wrong datasource")
            graf = collect(grafana, "/api/datasources/proxy/uid/v3-lab-prometheus/api/v1/query", {"Authorization": auth})
            dash = get(grafana, "/api/dashboards/uid/aiops-v3-lab", {"Authorization": auth})
            require({p["title"] for p in dash["dashboard"]["panels"]} == set(["Runs Total","Runs Running","Blocked Runs","Resolved Runs","Twin Nodes","Evidence","Scrape availability (1=success, 0=failure)","Run lifecycle — historical counts","Twin state & Evidence history","Collection continuity — successful scrapes (%)","Twin Degraded","Twin Failed"]), "dashboard panel inventory")
            # A range query can lag the first successful instant scrape.
            # Verify actual historical data through the same Grafana proxy.
            historical = {}
            # Count raw scrapes, not repeated evaluation points.
            scrape_samples = query(prom, "/api/v1/query", 'count_over_time(up{job=~"v3-(core|twin|evidence|policy|worker)"}[2m])')
            require(len(scrape_samples)==5 and all(float(row["value"][1])>=7 for row in scrape_samples), "need seven actual scrapes per target")
            end = int(time.time()) - 1
            capture_window = {"from_ms":(end-120)*1000,"to_ms":end*1000}
            for panel in dash["dashboard"]["panels"]:
                if panel["type"] != "timeseries":
                    continue
                for target in panel["targets"]:
                    expr = target["expr"]
                    args = urlencode({"query":expr,"start":end-120,"end":end,"step":10})
                    doc = get(grafana, "/api/datasources/proxy/uid/v3-lab-prometheus/api/v1/query_range?" + args, {"Authorization":auth})
                    require(doc["status"]=="success" and doc["data"]["resultType"]=="matrix", "range query failed")
                    series = doc["data"]["result"]
                    require(series and all(len(row["values"])>=7 for row in series), "range history not ready: "+panel["title"])
                    historical[panel["title"]+" / "+target["refId"]] = {"series":len(series),"minimum_samples":min(len(row["values"]) for row in series)}
            break
        except (OSError, ValueError, KeyError, RuntimeError):
            if attempt == 59:
                raise
            time.sleep(2)
    require(out.is_dir() and not out.is_symlink() and not any(out.iterdir()), "fresh output")
    # Keep successful API checks even if the UI subsequently fails.
    checkpoint = {"classification":"V3_OBSERVABILITY_API_ONLY","result":"PASS",
                  "source_sha":sha,"scrape_targets":5,"metrics":values,"grafana_metrics":graf,"historical_queries":historical,
                  "browser_qualified":False,"canonical_counts_unchanged":False,
                  "production_authorized":False,"enterprise_runtime_qualified":False}
    (out.parent / "api-checkpoint.json").write_text(json.dumps(checkpoint,sort_keys=True,indent=2)+"\n")
    print(json.dumps(checkpoint,sort_keys=True),flush=True)
    # Each console is a separate acceptance boundary. Never skip Grafana
    # because the Prometheus UI failed to render.
    verdicts, diagnostics = {}, {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            for name, base in (("prometheus", prom), ("grafana", grafana)):
                context = browser.new_context(viewport={"width": 1920, "height": 1080},
                                              device_scale_factor=1, service_workers="block", locale="en-US", timezone_id="UTC")
                allowed = urlsplit(base).netloc
                context.route("**/*", lambda route: route.continue_() if
                              urlsplit(route.request.url).netloc == allowed else route.abort())
                page = context.new_page()
                failures, js_errors, bad_responses = [], [], []
                # Only record path/status and bounded runtime errors; no headers,
                # query strings, response bodies, or login page diagnostics.
                def asset(url):
                    u = urlsplit(url)
                    return u.path[:200] if u.netloc == allowed else "OFF_ORIGIN"
                def bounded(items, item):
                    if len(items) < 30:
                        items.append(item)
                page.on("pageerror", lambda error: bounded(js_errors, str(error).replace(password, "[redacted]")[:240])
                        if name == "prometheus" else None)
                page.on("requestfailed", lambda request: bounded(failures, asset(request.url)))
                page.on("response", lambda response: bounded(bad_responses,
                        {"path":asset(response.url),"status":response.status}) if response.status >= 400 else None)
                phase = "navigation"
                try:
                    if name == "prometheus":
                        response = page.goto(base + "/targets", wait_until="domcontentloaded")
                        require(response is not None and response.ok and urlsplit(page.url).netloc == allowed,
                                "Prometheus navigation")
                        phase = "prometheus-visible-targets"
                        for job in sorted(jobs):
                            page.wait_for_function(
                                "job => document.body.innerText.split(/[^A-Za-z0-9_-]+/).includes(job)",
                                arg=job, timeout=30000)
                        page.screenshot(path=str(out / "prometheus-targets.png"), animations="disabled")
                    else:
                        page.goto(base + "/login", wait_until="domcontentloaded")
                        phase = "grafana-login-form"
                        page.locator('input[name="user"]').fill("admin")
                        page.locator('input[name="password"]').fill(password)
                        page.get_by_role("button", name=re.compile("log in|sign in", re.I)).click()
                        phase = "grafana-login-completion"
                        page.wait_for_url(lambda u: "/login" not in urlsplit(u).path, timeout=30000)
                        page.goto(base + "/d/aiops-v3-lab?" + urlencode({"from":capture_window["from_ms"],"to":capture_window["to_ms"]}), wait_until="domcontentloaded")
                        phase = "grafana-dashboard-panels"
                        for title in ("Runs Total", "Runs Running", "Blocked Runs", "Resolved Runs", "Twin Nodes", "Evidence", "Twin Degraded", "Twin Failed", "Run lifecycle — historical counts", "Scrape availability (1=success, 0=failure)"):
                            expect(page.get_by_text(title, exact=True).first).to_be_visible(timeout=30000)
                        page.wait_for_timeout(3000)
                        expect(page.get_by_text("No data", exact=True)).to_have_count(0, timeout=30000)
                        page.screenshot(path=str(out / "grafana-command-center.png"), animations="disabled")
                        phase = "grafana-historical-panels"
                        # Grafana native focused panel, not a second capture of the overview.
                        page.goto(base + "/d/aiops-v3-lab?" + urlencode({"from":capture_window["from_ms"],"to":capture_window["to_ms"],"viewPanel":"panel-9"}), wait_until="domcontentloaded")
                        expect(page.get_by_text("Twin state & Evidence history", exact=True).first).to_be_visible(timeout=30000)
                        expect(page.get_by_text("Runs Total", exact=True)).not_to_be_visible(timeout=30000)
                        expect(page.get_by_text("No data", exact=True)).to_have_count(0, timeout=30000)
                        page.wait_for_timeout(2000)
                        page.screenshot(path=str(out / "grafana-history.png"), animations="disabled")
                        require((out/"grafana-history.png").read_bytes() != (out/"grafana-command-center.png").read_bytes(), "duplicate Grafana captures")
                    verdicts[name] = "PASS"
                except Exception as exc:
                    verdicts[name] = "FAIL"
                    if name == "prometheus":
                        try:
                            page.screenshot(path=str(out.parent / "prometheus-ui-diagnostic.png"), animations="disabled")
                        except Exception:
                            pass
                    diagnostics[name] = {"exception":type(exc).__name__, "phase":phase}
                finally:
                    diagnostics.setdefault(name, {}).update({"page_errors":js_errors, "failed_resources":failures,
                                                            "http_errors":bad_responses})
                    context.close()
            diagnostics["chromium_version"] = browser.version
        finally:
            browser.close()
    (out.parent / "browser-diagnostics.json").write_text(json.dumps(diagnostics,sort_keys=True,indent=2)+"\n")
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in out.glob("*.png")}
    complete = verdicts == {"prometheus":"PASS","grafana":"PASS"} and set(files)=={"prometheus-targets.png","grafana-command-center.png","grafana-history.png"} and len(set(files.values()))==3
    receipt = {"classification":"V3_SOURCE_LAB_OBSERVABILITY_ONLY", "result":"PASS" if complete else "PARTIAL",
               "source_sha":sha,"scrape_targets":5,"metrics":values,"grafana_metrics":graf,
               "browser_verdicts":verdicts,"captures":files,"historical_queries":historical,"capture_window":capture_window,
               "distinct_capture_hashes":len(set(files.values())),"business_campaign_executed":False,
               "production_authorized":False,"enterprise_runtime_qualified":False}
    (out / "receipt.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    require(complete, "one or more console captures failed")


if __name__ == "__main__":
    run(origin(sys.argv[1]), origin(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text()), Path(sys.argv[4]))
