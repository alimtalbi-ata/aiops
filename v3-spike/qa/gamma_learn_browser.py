"""Desktop verification against the real operator.html and pinned historical cases."""
from pathlib import Path
import json
import hashlib
import sys
from novashop_gamma_replay_browser import serve, require, sync_playwright, expect
from gamma_learn_snapshot import build


def run(s3, redis, out, sha):
    raw = build(s3, redis)
    rows = json.loads(raw)
    out.mkdir(parents=True, exist_ok=True)
    records = []
    with serve() as url, sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width, height in ((1440, 900), (1920, 1080)):
            p = browser.new_page(viewport={"width": width, "height": height})
            p.set_default_timeout(6000)
            errors, requests = [], []
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.goto(url, wait_until="networkidle")
            p.on("request", lambda r: requests.append(r.method))
            p.locator('a[href="#learn-desk"]').click()
            panel = p.locator("#learn-desk")
            expect(p.locator("#ld-result")).to_be_visible()
            def capture(label):
                panel.evaluate("el => el.scrollIntoView({block:'start',behavior:'instant'})")
                require(panel.evaluate("el => el.scrollWidth <= el.clientWidth + 1"))
                path = out / f"gamma-{label}-{width}.png"
                if label == "proof":
                    panel.screenshot(path=str(path), animations="disabled")
                else:
                    p.screenshot(path=str(path), animations="disabled")
                records.append({"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
            for key, row in zip(("s3", "redis"), rows):
                p.locator("#ld-"+key).click()
                expect(p.locator("#ld-models tr")).to_have_count(2)
                expect(p.locator("#ld-total")).to_have_text(str(sum(x["total_tokens"] for x in row["calls"]))+" tokens")
                expect(p.locator("#ld-asset")).to_have_text(row["scope"])
                for field in ("source_run_id", "comparison_run_id"):
                    p.locator("#ld-query").fill(row[field])
                    p.locator("#ld-query").press("Enter")
                    expect(p.locator("#ld-source")).to_have_text(row["source_run_id"])
                    expect(p.locator("#ld-compare")).to_have_text(row["comparison_run_id"])
                capture(key)
                p.locator("#ld-audit summary").click()
                for value in [row["case_id"], row["history_sha256"], *row["evidence"], *row["comparison"]]:
                    expect(p.locator("#ld-proof")).to_contain_text(value)
                if key == "redis":
                    capture("proof")
            p.locator("#ld-query").fill("RUN-0000000000000000")
            p.locator("#ld-query").press("Enter")
            expect(p.locator("#ld-status")).to_contain_text("UNKNOWN / DENY")
            expect(p.locator("#ld-result")).to_be_hidden()
            expect(p.locator("#ld-proof")).to_be_empty()
            expect(p.locator("#ld-models")).to_be_empty()
            require(not errors and not requests)
            p.close()
        bad = browser.new_page()
        def tamper(route):
            response = route.fetch()
            route.fulfill(response=response, body=response.text().replace(raw, raw+" "))
        bad.route(url, tamper)
        bad.goto(url, wait_until="networkidle")
        expect(bad.locator("#ld-status")).to_contain_text("UNKNOWN / DENY", timeout=5000)
        expect(bad.locator("#ld-result")).to_be_hidden()
        browser.close()
    report = dict(result="PASS", source_sha=sha, captures=records, run_lookups_per_viewport=4,
                  unknown_run_cleared=True, tamper_rejected=True, browser_requests_after_load=0,
                  classification="GAMMA_HISTORICAL_LAB_ONLY", production_authorized=False,
                  new_model_calls=0, new_actions=0)
    (out/"report.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:4]), sys.argv[4])
