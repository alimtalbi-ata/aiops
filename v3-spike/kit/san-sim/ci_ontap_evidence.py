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
            self.proc.wait(timeout=10)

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
