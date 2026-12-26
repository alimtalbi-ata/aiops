"""CI-only HTTPS receiver process, with identities isolated from Core."""
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import ssl
import subprocess
import sys
import time
from urllib.request import HTTPSHandler, ProxyHandler, build_opener

from observed_enterprise_http_adapter import EnterpriseObservedHTTPAdapter, _RejectRedirects


class EvidenceProcess:
    def __init__(self, directory, tenant):
        self.tenant = tenant
        self.secret = secrets.token_hex(32)
        self.cert = str(Path(directory) / "receiver.crt")
        self.key = str(Path(directory) / "receiver.key")
        self.url = "https://127.0.0.1:18082"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
                        "-days", "1", "-keyout", self.key, "-out", self.cert],
                       check=True, stderr=subprocess.PIPE)
        self.transport = build_opener(ProxyHandler({}), _RejectRedirects(),
            HTTPSHandler(context=ssl.create_default_context(cafile=self.cert))).open
        self.proc = None

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)

    def start(self):
        self.stop()
        app = os.environ["OBSERVED_TEST_APP"]
        env = {k: os.environ[k] for k in ("PATH", "HOME", "AIOPS_OBSERVED_WRITER_DATABASE_URL",
                                          "AIOPS_OBSERVED_READER_DATABASE_URL")}
        env.update(PYTHONPATH=app + os.pathsep + app + "/evidence",
                   AIOPS_OBSERVED_HTTP_ENABLED="1",
                   AIOPS_OBSERVED_SERVICE_HMAC_SECRET=self.secret)
        self.proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "evidence.main:app",
            "--host", "127.0.0.1", "--port", "18082", "--ssl-keyfile", self.key,
            "--ssl-certfile", self.cert], env=env, cwd=app)
        for _ in range(80):
            if self.proc.poll() is not None:
                break
            try:
                with self.transport(self.url + "/health", timeout=1) as response:
                    if json.load(response)["component"] == "evidence":
                        return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("Evidence HTTPS startup failed")

    def adapter(self, rid, tenant=None):
        def encode(raw):
            return base64.urlsafe_b64encode(raw).decode().rstrip("=")
        tenant = tenant or self.tenant
        claims = dict(sub="ci-ontap", tenant_id=tenant, aud="aiops-observed-evidence",
                      exp=int(time.time()) + 120)
        body = encode(json.dumps(claims).encode())
        sig = encode(hmac.new(self.secret.encode(), body.encode(), hashlib.sha256).digest())
        return EnterpriseObservedHTTPAdapter(base_url=self.url, bearer_token=body + "." + sig,
            authorization=dict(tenant_id=tenant, core_run_id=rid, authorized=True),
            transport=self.transport)


def exercise_operator(port, cookie, run, source_ids, attached):
    """Use the complete GAMMA page, including its real same-origin HTTP readers."""
    from playwright.sync_api import sync_playwright
    name, value = cookie.split("=", 1)
    output = Path(__file__).parent / "gamma-core-screenshots"
    output.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        for width, height in ((1920, 1080), (1600, 1000), (1440, 900)):
            page = browser.new_page(viewport={"width": width, "height": height})
            page.set_default_timeout(8000)
            page.context.add_cookies([dict(name=name, value=value,
                url=f"https://127.0.0.1:{port}/", secure=True, httpOnly=True)])
            page.goto(f"http://127.0.0.1:{port}/", wait_until="domcontentloaded")
            panel = page.locator("#ontap-e17")
            try:
                page.get_by_role("link", name="Examiner un incident ONTAP", exact=True).click()
                page.locator("#e17-original").fill(run)
                panel.get_by_role("button", name="Lire les observations").click()
                panel.locator(".ot-phase").nth(2).wait_for()
                panel.get_by_role("button", name="Relire les Evidence Enterprise").click()
                panel.get_by_text("Trois sources Enterprise relues et vérifiées").wait_for()
                for eid in source_ids:
                    if eid not in panel.locator(".ot-evidence-result").inner_text():
                        raise AssertionError("E17 identity missing from GAMMA")
                panel.get_by_role("button", name="Vérifier le Run Core").click()
                panel.get_by_text("3 copies Evidence relues pour le Run Core", exact=True).wait_for()
                detail = panel.locator(".ot-core-result").inner_text()
                if not all(key in detail for key in [
                        attached["core"]["run"]["run_id"], *attached["published_evidence_ids"]]):
                    raise AssertionError("Core receipt missing from GAMMA")
                panel.screenshot(path=str(output / f"live-ontap-{width}x{height}.png"))
                print(f"GAMMA_ONTAP_HTTPS_PASS {width}x{height}")
            except Exception:
                page.screenshot(path=str(output / f"failure-{width}x{height}.png"))
                raise
            finally:
                page.close()
        browser.close()
