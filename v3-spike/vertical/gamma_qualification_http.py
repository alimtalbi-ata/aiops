"""One offline qualification at a time for the optional loopback LAB server."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time

PATH = "/api/v1/gamma/qualification"
RUNNER = Path(__file__).resolve().parents[1] / "kit/release-lab/demo_addon_qualify.py"
NAMES = ("extended", "differential", "uncertainty")


class Jobs:
    def __init__(self):
        self.lock = threading.Lock()
        self.state = dict(status="idle")

    def start(self):
        with self.lock:
            if self.state["status"] == "running":
                return 409, dict(self.state)
            self.state = dict(status="running", done=0, job=secrets.token_hex(12))
            threading.Thread(target=self.run, daemon=True).start()
            return 202, dict(self.state)

    def run(self):
        try:
            with tempfile.TemporaryDirectory() as temp:
                out = Path(temp) / "reports"
                args = [sys.executable, "-E", "-s", str(RUNNER), os.environ["GAMMA_OCI_STORE"],
                        os.environ["GAMMA_OCI_CANDIDATE"], str(out), "--expected", os.environ["GAMMA_OCI_ACTIVE"]]
                with subprocess.Popen(args, stdout=subprocess.DEVNULL) as proc:
                    while proc.poll() is None:
                        with self.lock:
                            self.state["done"] = sum((out / n / (n+".json")).is_file() for n in NAMES)
                        time.sleep(.25)
                    if proc.returncode:
                        raise ValueError("qualification failed")
                report = json.loads((out / "dashboard.json").read_bytes())
                if report["addon"]["live_requested"] is not False:
                    raise ValueError("unexpected live report")
            with self.lock:
                self.state.update(status="complete", done=3, report=report)
        except Exception:
            with self.lock:
                self.state.update(status="failed")


def catalog_dispatch(handler):
    """Read-only catalog for the explicitly enabled loopback LAB."""
    server = handler.server
    origin = "http://127.0.0.1:%d" % server.server_port
    if not (handler.command == "GET" and server.server_address[0] == "127.0.0.1"
            and handler.headers.get("Host") == origin[7:]
            and handler.headers.get("Origin", origin) == origin
            and hasattr(server, "qualification_jobs")):
        return handler.reply(403, b'{"status":"disabled"}')
    try:
        args = [sys.executable, "-E", "-s", str(RUNNER.with_name("demo_addon_install.py")),
                "catalog-active", os.environ["GAMMA_OCI_STORE"],
                "--expected", os.environ["GAMMA_OCI_ACTIVE"]]
        result = subprocess.run(args, capture_output=True, check=True, timeout=30)
        value = json.loads(result.stdout)
        if (value["active"] != os.environ["GAMMA_OCI_ACTIVE"]
                or value["schema"] != "aiops.demo.operator-catalog.v1"
                or value["production_authorized"] is not False
                or value["action_authorized"] is not False):
            raise ValueError("unverified catalog")
        return handler.reply(200, json.dumps(value).encode())
    except Exception:
        return handler.reply(503, b'{"status":"catalog_unavailable","policy":"DENY"}')


def dispatch(handler):
    server = handler.server
    origin = "http://127.0.0.1:%d" % server.server_port
    headers = handler.headers
    code, value = 403, {"status": "disabled"}
    if (server.server_address[0] == "127.0.0.1" and headers.get("Host") == origin[7:]
            and headers.get("Origin", origin) == origin and hasattr(server, "qualification_jobs")):
        jobs = server.qualification_jobs
        if handler.command == "GET":
            with jobs.lock:
                code, value = 200, dict(jobs.state)
        elif (headers.get("Origin") == origin and headers.get("X-Gamma-Lab") == "offline"
              and headers.get("Content-Length", "0") == "0" and not headers.get("Transfer-Encoding")):
            code, value = jobs.start()
    handler.reply(code, json.dumps(value).encode())
