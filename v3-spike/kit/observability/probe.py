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
            require(len(dash["dashboard"]["panels"]) == 7, "dashboard panel count")
            break
        except (OSError, ValueError, KeyError, RuntimeError):
            if attempt == 59:
                raise
            time.sleep(2)
    require(out.is_dir() and not out.is_symlink() and not any(out.iterdir()), "fresh output")
    # Keep successful API checks even if the UI subsequently fails.
    checkpoint = {"classification":"V3_OBSERVABILITY_API_ONLY","result":"PASS",
                  "source_sha":sha,"scrape_targets":5,"metrics":values,"grafana_metrics":graf,
                  "browser_qualified":False,"canonical_counts_unchanged":False,
                  "production_authorized":False,"enterprise_runtime_qualified":False}
    (out.parent / "api-checkpoint.json").write_text(json.dumps(checkpoint,sort_keys=True,indent=2)+"\n")
    print(json.dumps(checkpoint,sort_keys=True),flush=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            context = browser.new_context(viewport={"width": 1920, "height": 1080},
                                          device_scale_factor=1, service_workers="block")
            allowed = {urlsplit(prom).netloc, urlsplit(grafana).netloc}
            context.route("**/*", lambda route: route.continue_() if
                          urlsplit(route.request.url).netloc in allowed else route.abort())
            page = context.new_page()
            response = page.goto(prom + "/targets", wait_until="domcontentloaded")
            require(response is not None and response.ok and urlsplit(page.url).netloc == urlsplit(prom).netloc,
                    "Prometheus navigation")
            # Pool labels may include counts or other visible text in the current UI.
            # Require all five pool names as distinct tokens, not a particular DOM label.
            try:
                for job in sorted(jobs):
                    page.wait_for_function(
                        "job => document.body.innerText.split(/[^A-Za-z0-9_-]+/).includes(job)",
                        arg=job, timeout=30000)
            except Exception:
                # Preserve only the Prometheus page, never a Grafana login or credentials.
                page.screenshot(path=str(out.parent / "prometheus-ui-diagnostic.png"), animations="disabled")
                raise
            page.screenshot(path=str(out / "prometheus-targets.png"), animations="disabled")
            page.goto(grafana + "/login", wait_until="domcontentloaded")
            page.locator('input[name="user"]').fill("admin")
            page.locator('input[name="password"]').fill(password)
            page.get_by_role("button", name=re.compile("log in|sign in", re.I)).click()
            page.wait_for_url(lambda u: "/login" not in urlsplit(u).path, timeout=30000)
            page.goto(grafana + "/d/aiops-v3-lab", wait_until="domcontentloaded")
            for title in ("Runs Total", "Runs Running", "Blocked Runs", "Resolved Runs", "Twin Nodes", "Evidence"):
                expect(page.get_by_text(title, exact=True).first).to_be_visible(timeout=30000)
            page.wait_for_timeout(3000)
            require("No data" not in page.locator("body").inner_text(), "dashboard missing data")
            page.screenshot(path=str(out / "grafana-command-center.png"), animations="disabled")
        finally:
            browser.close()
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in out.glob("*.png")}
    require(len(files) == 2, "capture count")
    receipt = {"classification":"V3_SOURCE_LAB_OBSERVABILITY_ONLY", "result":"PASS",
               "source_sha":sha,"scrape_targets":5,"metrics":values,"grafana_metrics":graf,
               "captures":files,"business_campaign_executed":False,"production_authorized":False,
               "enterprise_runtime_qualified":False}
    (out / "receipt.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    run(origin(sys.argv[1]), origin(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text()), Path(sys.argv[4]))
