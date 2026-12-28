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
GROUPS = {"extended": {"extended": 203}, "differential": {"differential": 60},
          "uncertainty": {"CONTROL": 60, "MISSING": 30, "CONFLICT": 30, "BOTH": 30}}


def verify_report(report, names, active):
    addon = report["addon"]
    if (addon["live_requested"] is not False or addon["campaigns"] != list(names)
            or addon["active"] != active or addon["incomplete"] != []
            or addon["revision"] != os.environ["GITHUB_SHA"] or report["sha"] != addon["revision"]):
        raise ValueError("unexpected offline report identity")
    expected = {group: size for name in names for group, size in GROUPS[name].items()}
    campaigns = report["campaigns"]
    if campaigns.keys() != expected.keys() or any(
            campaigns[group] != dict(total=size, idle=size, assessed=0, correct=0,
                                     chronology=0, abstained=0, incomplete=0)
            for group, size in expected.items()):
        raise ValueError("unexpected offline report counts")


class Jobs:
    def __init__(self):
        self.lock = threading.Lock()
        self.state = dict(status="idle")

    def start(self, selection="all"):
        if selection != "all" and selection not in NAMES:
            return 400, {"status": "invalid_campaign"}
        names = NAMES if selection == "all" else (selection,)
        with self.lock:
            if self.state["status"] == "running":
                return 409, dict(self.state)
            self.state = dict(status="running", done=0, total=len(names),
                              campaigns=list(names), job=secrets.token_hex(12))
            threading.Thread(target=self.run, args=(names,), daemon=True).start()
            return 202, dict(self.state)

    def run(self, names):
        try:
            with tempfile.TemporaryDirectory() as temp:
                out = Path(temp) / "reports"
                active = os.environ["GAMMA_OCI_ACTIVE"]
                args = [sys.executable, "-E", "-s", str(RUNNER), os.environ["GAMMA_OCI_STORE"],
                        os.environ["GAMMA_OCI_CANDIDATE"], str(out), "--expected", active]
                if len(names) == 1:
                    args.extend(["--only", names[0]])
                with subprocess.Popen(args, stdout=subprocess.DEVNULL) as proc:
                    while proc.poll() is None:
                        with self.lock:
                            self.state["done"] = sum((out / n / (n+".json")).is_file() for n in names)
                        time.sleep(.25)
                    if proc.returncode:
                        raise ValueError("qualification failed")
                report = json.loads((out / "dashboard.json").read_bytes())
                verify_report(report, names, active)
            with self.lock:
                self.state.update(status="complete", done=len(names), report=report)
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
        elif (handler.command == "POST" and headers.get("Origin") == origin and headers.get("X-Gamma-Lab") == "offline"
              and headers.get("Content-Length", "0") == "0" and not headers.get("Transfer-Encoding")):
            selections = headers.get_all("X-Gamma-Campaign", [])
            if len(selections) > 1:
                code, value = 400, {"status": "invalid_campaign"}
            else:
                code, value = jobs.start(selections[0] if selections else "all")
    handler.reply(code, json.dumps(value).encode())
