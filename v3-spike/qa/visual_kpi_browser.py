"""Render the existing source UI and provisioned observability dashboard, not a product recipe."""
import base64
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit
import secrets
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OBS = ROOT / "v3-spike/kit/observability"
UI = ROOT / "v3-spike/vertical/operator.html"
BASE = "http://127.0.0.1:19051"
SAMPLE = (
    ("aiops_runs_total", "v3-core", 12), ("aiops_runs_running", "v3-core", 2),
    ("aiops_runs_blocked", "v3-core", 1), ("aiops_runs_resolved", "v3-core", 9),
    ("aiops_twin_nodes", "v3-twin", 32), ("aiops_evidence_total", "v3-evidence", 24),
    ("aiops_twin_degraded", "v3-twin", 3), ("aiops_twin_failed", "v3-twin", 1),
)
STEPS = ("Select", "Understand", "Decide", "Intervene", "Verify")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def docker(*args):
    try:
        p = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=360)
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError("Docker command unavailable or timed out") from None
    if p.returncode:
        raise RuntimeError("Docker command failed: " + args[0])
    return p.stdout.strip()


def image(tag):
    docker("pull", "--platform", "linux/amd64", tag)
    row, = json.loads(docker("image", "inspect", tag))
    repo = tag.rsplit(":", 1)[0]
    matches = [d for d in row["RepoDigests"] if d.startswith(repo + "@sha256:")]
    require(len(matches) == 1, "image digest unresolved")
    return matches[0]


def api(path, auth):
    with urlopen(Request(BASE + path, headers={"Authorization": auth}), timeout=5) as response:
        return json.load(response)


def wait_dashboard(auth):
    until = time.monotonic() + 85
    while time.monotonic() < until:
        try:
            return api("/api/dashboards/uid/aiops-v3-lab", auth)["dashboard"]
        except (OSError, KeyError):
            time.sleep(2)
    raise RuntimeError("Grafana dashboard not ready")


def fixture_rules(path):
    rules = SAMPLE + tuple(("up", f"v3-{role}", 1) for role in ("core", "twin", "evidence", "policy", "worker"))
    body = ["groups:", "  - name: ux_fixture", "    interval: 2s", "    rules:"]
    for metric, job, value in rules:
        body += [f"      - record: {metric}", f"        expr: vector({value})",
                 f"        labels: {{job: {job}}}"]
    (path / "rules.yml").write_text("\n".join(body) + "\n")
    (path / "prometheus.yml").write_text("rule_files: [/fixtures/rules.yml]\n")
    path.chmod(0o755)


def capture(browser, out, password):
    for w, h in (() if os.getenv("V3_UX_GRAFANA_ONLY") == "1" else ((1440, 900), (1920, 1080))):
        page = browser.new_page(viewport={"width": w, "height": h})
        page.goto(UI.as_uri())
        guide = page.get_by_role("group", name="From incident to verified recovery")
        require(guide.is_visible(), "missing operator guide")
        items = guide.get_by_role("listitem")
        require(items.count() == 5, "invalid journey")
        require(all(name in items.nth(i).inner_text() for i, name in enumerate(STEPS)), "step order")
        require(guide.get_by_text("Workflow completed ≠ service recovered.").is_visible(), "Verify caveat")
        require(guide.get_by_text("Operator guide · not a live status").is_visible(), "status caveat")
        opener = page.locator("#overview-persisted-open")
        require(opener.count() == 1, "persisted opener missing")
        require(opener.is_disabled() or not opener.is_visible(), "opening guard")
        page.screenshot(path=out / f"gamma-source-{w}x{h}.png")
        geometry = items.evaluate_all("""xs => xs.map(x => {
            const b = x.getBoundingClientRect();
            const r = document.createRange();
            const textFits = Array.from(x.querySelectorAll('div, small')).every(part => {
                r.selectNodeContents(part);
                return Array.from(r.getClientRects()).every(t => t.left >= b.left-1 && t.right <= b.right+1);
            });
            return [Math.round(b.left), Math.round(b.right), textFits, getComputedStyle(x).backgroundColor];
        })""")
        print(f"GAMMA_LAYOUT_CARDS_ONLY {w} {geometry}", flush=True)
        require(all(0 <= l < r <= w and fits for l, r, fits, _ in geometry)
                and len({color for _, _, _, color in geometry}) == 5, "viewport or step colors")
        page.close()
    # Reuse the valid locale of the native NAS Grafana recipe; runner POSIX locale
    # was rejected by Intl.NumberFormat before any dashboard code rendered.
    p = browser.new_page(viewport={"width": 1920, "height": 1080}, locale="en-US")
    auth = "Basic " + base64.b64encode(("admin:" + password).encode()).decode()

    blocked = []
    def classify_url(url):
        u = urlsplit(url)
        category = ("ASSET" if "/public/" in u.path else
                    "QUERY" if u.path == "/api/ds/query" else "OTHER")
        return [u.scheme if u.scheme in ("https", "http", "data", "blob") else "OTHER",
                u.netloc == urlsplit(BASE).netloc, category]

    def same_origin(route):
        req = route.request
        if not req.url.startswith(BASE + "/"):
            blocked.append(classify_url(req.url) + [req.resource_type])
            return route.abort()
        if req.method not in ("GET", "HEAD") and not (
            req.method == "POST" and req.url.split("?", 1)[0] == BASE + "/api/ds/query"
        ):
            return route.abort()
        if classify_url(req.url)[2] == "ASSET":
            return route.continue_()
        return route.continue_(headers={**req.headers, "authorization": auth})

    p.route("**/*", same_origin)
    failures = []
    errors = []
    scripts = []
    requestfailed = []
    browser_console = []
    def classify_console(msg):
        if msg.type not in ("error", "warning"):
            return
        words = msg.text.lower()
        markers = ("content security policy", "integrity", "mime", "module", "refused",
                   "blocked", "authentication", "permission", "plugin", "chunk", "net::")
        hits = [x for x in markers if x in words]
        if any(word in words for word in ("header", "authorization", "password", "token", "cookie", "secret")):
            summary = "REDACTED"
        else:
            summary = re.sub(r"https?://[^\s]+", "[URL]", msg.text)
            summary = re.sub(r"[a-zA-Z0-9_=-]{20,}", "[ID]", summary)
            summary = re.sub(r"[^a-zA-Z0-9 .:,()\[\]_-]", " ", summary)[:160]
        browser_console.append([msg.type, hits or ["OTHER"], summary])
    p.on("console", classify_console)
    def watch_script(r):
        if r.request.resource_type == "script":
            mime = r.headers.get("content-type", "").split(";",1)[0].lower()
            scripts.append(classify_url(r.url) + [r.status,
                "JS" if "javascript" in mime else "HTML" if "html" in mime else "OTHER"])
    p.on("pageerror", lambda _: errors.append("JS_ERROR"))
    p.on("response", watch_script)
    p.on("requestfailed", lambda r: requestfailed.append(classify_url(r.url) + [r.resource_type]))
    p.on("response", lambda r: failures.append((r.request.resource_type, r.status))
         if r.url.startswith(BASE + "/") and r.status >= 400 else None)
    rsp = p.goto(BASE + "/d/aiops-v3-lab/command-center?orgId=1&from=now-5m&to=now&kiosk",
                 wait_until="domcontentloaded")
    try:
        p.get_by_text("Blocked Runs", exact=True).first.wait_for(timeout=25000)
        p.get_by_text("Resolved Runs", exact=True).first.wait_for(timeout=15000)
        p.get_by_text("1", exact=True).first.wait_for(timeout=25000)
        p.get_by_text("9", exact=True).first.wait_for(timeout=25000)
    except Exception:
        body = p.locator("body").inner_text(timeout=3000).lower()
        script_tags = p.locator("script[src]").evaluate_all("(xs) => xs.map(x => x.src)")
        assets = []
        for url in script_tags:
            if not url.startswith(BASE + "/") or classify_url(url)[2] != "ASSET":
                continue
            try:
                with urlopen(Request(url, headers={"Authorization": auth}), timeout=3) as raw:
                    typ = raw.headers.get_content_type()
                    assets.append([raw.status, "JS" if "javascript" in typ else "HTML" if "html" in typ else "OTHER"])
            except OSError:
                assets.append(["READ_FAILED"])
        print("GRAFANA_VIEW_DIAGNOSTIC", json.dumps({
            "status": rsp.status if rsp else None,
            "at_login": "/login" in p.url,
            "at_dashboard": "/d/aiops-v3-lab/" in p.url,
            "asset_load_message": "application files" in body,
            "mentions_blocked_runs": "blocked runs" in body,
            "mentions_no_data": "no data" in body,
            "resource_failures": failures[:24],
            "js_error_count": len(errors),
            "script_origin_categories": [classify_url(u) for u in script_tags][:24],
            "asset_http_recheck": assets[:24],
            "browser_scripts": scripts[:24],
            "blocked_requests": blocked[:24],
            "browser_request_failures": requestfailed[:24],
            "console_categories": browser_console[:24],
            "has_csp": bool(rsp.headers.get("content-security-policy")) if rsp else False,
            "script_tag_attributes": p.locator("script[src]").evaluate_all("""xs => xs.map(
                x => [x.type === 'module', x.async, x.defer, Boolean(x.integrity), Boolean(x.nonce)])"""),
        }), flush=True)
        raise
    p.screenshot(path=out / "grafana-native-fixture-1920x1080.png")
    p.close()


def main(out):
    require(out.is_dir(), "missing output dir")
    expected = json.loads((OBS / "grafana-dashboard.json").read_text())
    graf = image("grafana/grafana:13.2.2")
    prom = image("prom/prometheus:v3.14.0")
    prefix = "ux-" + secrets.token_hex(4)
    password = secrets.token_urlsafe(27)
    auth = "Basic " + base64.b64encode(("admin:" + password).encode()).decode()
    docker("network", "create", prefix)
    try:
        with tempfile.TemporaryDirectory(prefix="aiops-ux-fixture-") as loc:
            data = Path(loc)
            fixture_rules(data)
            docker("run", "-d", "--name", prefix + "-prom", "--network", prefix,
                   "--network-alias", "prometheus", "--security-opt", "no-new-privileges",
                   "--mount", f"type=bind,src={data},dst=/fixtures,readonly", prom,
                   "--config.file=/fixtures/prometheus.yml")
            docker("run", "-d", "--name", prefix + "-graf", "--network", prefix,
                   "--security-opt", "no-new-privileges", "-p", "127.0.0.1:19051:3000",
                   "-e", "GF_SECURITY_ADMIN_PASSWORD=" + password,
                   "-e", "GF_SERVER_ROOT_URL=" + BASE + "/",
                   "-e", "GF_ANALYTICS_REPORTING_ENABLED=false",
                   "-e", "GF_SECURITY_DISABLE_GRAVATAR=true",
                   "--mount", f"type=bind,src={OBS / 'grafana-provider.yml'},dst=/etc/grafana/provisioning/dashboards/default.yml,readonly",
                   "--mount", f"type=bind,src={OBS / 'grafana-datasource.yml'},dst=/etc/grafana/provisioning/datasources/default.yml,readonly",
                   "--mount", f"type=bind,src={OBS / 'grafana-dashboard.json'},dst=/var/lib/grafana/dashboards/aiops.json,readonly",
                   graf)
            actual = wait_dashboard(auth)
            require(len(actual["panels"]) == len(expected["panels"]) == 12,
                    "dashboard panel count")
            for x, y in zip(actual["panels"], expected["panels"]):
                require(x["id"] == y["id"] and x.get("description") == y.get("description")
                        and [t["expr"] for t in x["targets"]] == [t["expr"] for t in y["targets"]],
                        "Grafana readback mismatch")
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                try:
                    capture(browser, out, password)
                finally:
                    browser.close()
            receipt = {"classification": "SOURCE_VISUAL_PREVIEW_SYNTHETIC_GRAFANA_FIXTURE",
                       "source_sha": os.environ["GITHUB_SHA"], "grafana_image": graf, "prometheus_image": prom,
                       "product_runtime_qualified": False, "incident_replayed": False,
                       "production_authorized": False, "grafana_panels": 12,
                       "capture_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                          for p in sorted(out.glob("*.png"))}}
            (out / "receipt.json").write_text(json.dumps(receipt, sort_keys=True) + "\n")
    finally:
        subprocess.run(["docker", "rm", "-f", prefix + "-graf", prefix + "-prom"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        subprocess.run(["docker", "network", "rm", prefix],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
