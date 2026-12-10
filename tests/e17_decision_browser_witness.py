"""Browser witness for initial GAMMA decision rendering, not installed E17.

The real ASGI route is exercised with the existing signed OIDC test fixture.
Chromium sees only the exact ASGI status, headers and body. Requests are
intercepted; no network, application POST, discovery or real operator is used.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
import types
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright
from test_e17_private_landing import INCIDENT, ORIGIN, ROOT, RUN, no_command, private_app
import test_portal_oidc_session as donor
from portal.e17_decision_permission import DecisionGrant
from portal.e17_read_permission import ReadGrant

APP_BLOB = "65e3d69f4ecc8ba8bb83423e82e521be06753397"
SOURCE = "4d08d13a5dc56db98b2dd6bc1b414e3995a94517"


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def response():
    expiry = int(time.time()) + 600
    context = {"tenant_id": "ACME", "run_id": RUN, "incident_id": INCIDENT,
               "mode": "DEMO", "context_sha256": "b" * 64,
               "lab_action": {"action": "RESET_LAB_HTTP_DELAY",
                              "resource": "NODE-CI-E17-TEST", "target_id": "0"*32}}
    command = Mock(side_effect=no_command)
    reader = types.SimpleNamespace(read_grant=lambda scope: ReadGrant(scope, "e17:read", expiry, False))
    owner = donor.PortalOIDCCallbackTests("test_login_pkce_nonce_state_and_secure_cookie")
    owner.setUp()
    owner.client.close()
    try:
        app = private_app(lambda run: dict(context), command,
                          lambda scope: DecisionGrant(scope, "e17:decide", expiry, False))
        owner.client = TestClient(app, base_url=ORIGIN, follow_redirects=False)
        _, query = owner.login()
        require(owner.callback(query)[0].status_code == 303, "fixture OIDC rejected")
        with patch.dict(sys.modules, {"portal.e17_core_read_source": reader}):
            rendered = owner.client.get("/decision")
        require(rendered.status_code == 200 and not command.called, "HTML projection failed")
        return rendered
    finally:
        owner.tearDown()


def verify(chromium, output):
    app = (ROOT / "app/portal/e17_named_operator_app.py").read_bytes()
    blob = hashlib.sha1(f"blob {len(app)}\0".encode() + app).hexdigest()
    require(blob == APP_BLOB, "wrong application source")
    rendered = response()
    url = ORIGIN + "/decision"
    commands, errors = [], []
    headers = {key: value for key, value in rendered.headers.items()
               if key in {"content-type", "content-security-policy", "cache-control",
                          "x-content-type-options", "x-frame-options"}}
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=str(chromium), headless=True,
                                         args=["--disable-background-networking"])
        version = browser.version
        context = browser.new_context(viewport={"width": 1920, "height": 1080},
                                      service_workers="block")
        def route(r):
            if r.request.method == "GET" and r.request.url == url and r.request.is_navigation_request():
                r.fulfill(status=rendered.status_code, headers=headers, body=rendered.content)
            else:
                if r.request.method != "GET" or "/api/v1/e17/operator/" in r.request.url:
                    commands.append(r.request.method)
                r.abort()
        context.route("**/*", route)
        page = context.new_page()
        page.on("pageerror", lambda _: errors.append("JS_ERROR"))
        page.on("console", lambda m: errors.append("CSP_ERROR")
                if m.type == "error" and "Content Security Policy" in m.text else None)
        page.goto(url, wait_until="load")
        expect(page.get_by_role("heading", level=1)).to_contain_text("LAB uniquement")
        expect(page.locator("#decision-panel")).to_have_attribute("data-run", RUN)
        expect(page.locator("#decision-panel")).to_contain_text("RESET_LAB_HTTP_DELAY")
        expect(page.locator("#decision-panel")).to_contain_text("NODE-CI-E17-TEST")
        expect(page.locator("#request")).to_be_enabled()
        for name in ("approve", "refuse", "submit"):
            expect(page.locator("#" + name)).to_be_disabled()
        expect(page.get_by_role("status")).to_contain_text("Aucune action déclenchée")
        require(not page.evaluate("document.documentElement.scrollWidth > innerWidth"), "horizontal overflow")
        png = output / "E17-GAMMA-rendu-source-1920x1080.png"
        page.screenshot(path=str(png), animations="disabled")
        require(not commands and not errors, "unexpected command or browser error")
        context.close()
        browser.close()
    result = {"scope": "SOURCE_FIXTURE_RENDER_ONLY", "source_sha": SOURCE, "app_blob": blob,
              "browser_version": version, "fixture_run": RUN, "size": [1920, 1080],
              "enabled_on_load": ["request"], "disabled_on_load": ["approve", "refuse", "submit"],
              "command_attempts": len(commands), "authenticated_human_approval": False,
              "installed_oci_verified": False, "production_authorized": False,
              "png_sha256": hashlib.sha256(png.read_bytes()).hexdigest()}
    (output / "e17-decision-render.json").write_text(json.dumps(result, sort_keys=True) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chromium", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(mode=0o700, exist_ok=False)
    print(json.dumps(verify(args.chromium, args.output), sort_keys=True))
