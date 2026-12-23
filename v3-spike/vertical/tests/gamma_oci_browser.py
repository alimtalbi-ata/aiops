"""Real packaged GAMMA browser gate; no intercepted or fabricated responses."""
import json
import hashlib
import os
import subprocess
import re
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ORIGIN = "http://127.0.0.1:18080"

def main(out):
    os.umask(0o077)
    qa = os.environ.get('AIOPS_GAMMA_QA_PROXY') == '1'
    ci = os.environ.get("AIOPS_GAMMA_HOSTED_CI") == "1"
    assert not (qa and ci), "exclusive browser profiles"
    if ci:
        assert os.environ.get("GITHUB_ACTIONS") == "true"
        assert os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
        assert os.environ.get("GITHUB_REPOSITORY") == "alimtalbi-ata/aiops"
        assert os.getuid() != 0
        socket = f"unix:///run/user/{os.getuid()}/docker.sock"
        info = subprocess.check_output(["docker", "--host", socket, "info", "--format", "{{json .SecurityOptions}}"], text=True)
        assert "name=rootless" in info
        out.mkdir(parents=True, exist_ok=False)
        out.chmod(0o700)
    if qa:
        assert os.getuid() == 1001, 'QA account required'
        daemon = subprocess.check_output(['docker', '--host', 'unix:///run/user/1001/docker.sock', 'info', '--format', '{{.ID}}'], text=True).strip()
        assert daemon == '173c657c-9afa-4fbc-8757-377e050c7848', 'foreign daemon'
        out.mkdir(parents=True, exist_ok=False)
        out.chmod(0o700)
    elif not ci:
        out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        proxy = {'server': 'http://127.0.0.1:28180'} if (qa or ci) else None
        browser = pw.chromium.launch(**({'proxy': proxy, 'args': ['--proxy-bypass-list=<-loopback>']} if (qa or ci) else {}))
        context = browser.new_context(viewport={'width': 1920, 'height': 1080}, device_scale_factor=1)
        context.tracing.start(screenshots=True, snapshots=True, sources=False)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        def click_api(button, path):
            with page.expect_response(lambda r: r.url.startswith(ORIGIN + path), timeout=30000) as pending:
                page.locator(button).click()
            response = pending.value
            assert response.ok, (path, response.status)
            return response.json()
        try:
            page.goto(ORIGIN, wait_until="domcontentloaded")

            enterprise = page.locator(
                'header a[href="/enterprise/status"]'
            )
            if enterprise.count():
                expect(enterprise).to_have_count(1)
                expect(enterprise).to_be_visible()
                bounds = enterprise.bounding_box()
                assert bounds is not None
                assert bounds["x"] >= 0 and bounds["y"] >= 0
                assert bounds["x"] + bounds["width"] <= 1920
                assert bounds["y"] + bounds["height"] <= 1080
            page.screenshot(path=str(out / "gamma-desktop.png"))
            expect(page.locator("#dynamic-hitl-approve")).to_be_disabled()
            # Open technical controls through the existing operator entry when present.
            entry = page.locator(".gamma-catalogue .gamma-primary a[href='#dynamic-ingestion']")
            if entry.count():
                expect(page.locator("#dynamic-ingestion")).to_be_hidden()
                expect(page.locator("#ux-case")).to_be_hidden()
                entry.click()
                expect(page.locator("#dynamic-ingestion")).to_be_visible()
            publication = click_api("#create-dynamic", "/api/v1/ingest/create")
            run = publication["core"]["run"]["run_id"]
            assert re.fullmatch(r"RUN-[A-F0-9]{16}", run)
            expect(page.locator("#dynamic-result")).to_contain_text(run)
            for evidence in publication["stored_evidence"]:
                expect(page.locator("#dynamic-result")).to_contain_text(evidence["payload_hash"])
            decisions = []
            for approved, expected in [(True, "SIMULATE_ONLY"), (False, "DENY")]:
                pending = click_api("#dynamic-hitl-request", "/api/v1/hitl/dynamic/request")
                result = click_api("#dynamic-hitl-approve" if approved else "#dynamic-hitl-deny", "/api/v1/hitl/dynamic/decide")
                assert result["run_id"] == run and result["decision"] == expected
                assert result["production_authorized"] is False and result["executed_on_host"] is False
                expect(page.locator("#dynamic-hitl-result")).to_contain_text(expected + " — " + run)
                replay = page.evaluate("""async payload => {
                    const response = await fetch('/api/v1/hitl/dynamic/decide', {
                        method: 'POST', headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify(payload)
                    });
                    return {status: response.status, ok: response.ok, body: await response.json()};
                }""", {"run_id":run,"request_id":pending["request_id"],"approved":approved})
                assert replay["ok"] and replay["body"]["decision"] == "DENY", replay
                decisions.append(expected)
            page.screenshot(path=str(out / "gamma-hitl.png"), full_page=True)
            if entry.count():
                page.locator("#overview-run").select_option(run)
                page.locator("#overview-open").click()
                expect(page.locator("#ux-case")).to_be_visible(timeout=30000)
                expect(page.locator("#ux-run")).to_have_text(run)
                expect(page.locator(".gamma-catalogue")).to_be_hidden()
                page.locator("#ux-case nav button").first.click()
                expect(page.locator(".gamma-catalogue")).to_be_visible()
                page.locator("#ux-case nav button").nth(1).click()
                expect(page.locator(".gamma-catalogue")).to_be_hidden()
                page.screenshot(path=str(out / "gamma-active-dossier.png"))

            menu = page.locator("header details")
            if menu.count() and not menu.evaluate("(el) => el.open"):
                menu.locator("summary").click()
            page.locator("#clear").click()
            expect(page.locator("#dynamic-result")).to_have_text("UNKNOWN / DENY")
            expect(page.locator("#dynamic-hitl-approve")).to_be_disabled()
            page.locator("#e17-original").fill(run)
            page.locator("#e17-comparison").fill(run)
            page.locator("#e17-read").click()
            expect(page.locator("#e17-state")).to_contain_text("UNKNOWN / DENY")
            expect(page.locator("#e17-measures")).to_be_hidden()
            assert not errors, errors
            report = {"classification":"PACKAGED_GAMMA_CHROMIUM", "result":"PASS","run_id":run,"decisions":decisions,"e17":"NOT_RUN","production_authorized":False}
            (out / "browser.json").write_text(json.dumps(report, sort_keys=True))
            print(json.dumps(report, sort_keys=True))
        finally:
            context.tracing.stop(path=str(out / "trace.zip"))
            browser.close()
    if (out / "browser.json").is_file():
        names = ("browser.json", "gamma-desktop.png", "gamma-hitl.png", "trace.zip")
        if (out / "gamma-active-dossier.png").is_file():
            names += ("gamma-active-dossier.png",)
        manifest = {"classification": "GAMMA_BROWSER_EVIDENCE", "viewport": [1920, 1080],
                    "files": {name: hashlib.sha256((out / name).read_bytes()).hexdigest() for name in names},
                    "production_authorized": False}
        (out / "evidence-manifest.json").write_text(json.dumps(manifest, sort_keys=True))

if __name__ == "__main__":
    main(Path(sys.argv[1]))
