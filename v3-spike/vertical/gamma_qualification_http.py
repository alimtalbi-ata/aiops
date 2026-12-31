"""One offline qualification at a time for the optional loopback LAB server."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time

from gamma_qualification_history import LIMIT, History, compare_series, diagnostics

PATH = "/api/v1/gamma/qualification"
RUNNER = Path(__file__).resolve().parents[1] / "kit/release-lab/demo_addon_qualify.py"
NAMES = ("extended", "differential", "uncertainty")
GROUPS = {"extended": {"extended": 203}, "differential": {"differential": 60},
          "uncertainty": {"CONTROL": 60, "MISSING": 30, "CONFLICT": 30, "BOTH": 30}}


def verify_report(report, names, active, revision=None):
    revision = os.environ["GITHUB_SHA"] if revision is None else revision
    if not re.fullmatch(r"[a-f0-9]{40}", revision) or not re.fullmatch(r"sha256:[a-f0-9]{64}", active):
        raise ValueError("invalid report identity")
    addon = report["addon"]
    if (addon["live_requested"] is not False or addon["campaigns"] != list(names)
            or addon["active"] != active or addon["incomplete"] != []
            or addon["revision"] != revision or report["sha"] != addon["revision"]):
        raise ValueError("unexpected offline report identity")
    expected = {group: size for name in names for group, size in GROUPS[name].items()}
    campaigns = report["campaigns"]
    if campaigns.keys() != expected.keys() or any(
            campaigns[group] != dict(total=size, idle=size, assessed=0, correct=0,
                                     chronology=0, abstained=0, incomplete=0)
            for group, size in expected.items()):
        raise ValueError("unexpected offline report counts")


def validate_metadata(metadata):
    if (set(metadata) != {"job", "campaigns", "revision", "active", "completed_at"}
            or not re.fullmatch(r"[a-f0-9]{24}", metadata["job"])
            or not (metadata["campaigns"] == list(NAMES)
                    or metadata["campaigns"] in [[name] for name in NAMES])
            or not re.fullmatch(r"[a-f0-9]{40}", metadata["revision"])
            or not re.fullmatch(r"sha256:[a-f0-9]{64}", metadata["active"])
            or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", metadata["completed_at"])):
        raise ValueError("invalid history metadata")
    datetime.strptime(metadata["completed_at"], "%Y-%m-%dT%H:%M:%SZ")
    return metadata


def installed_noc(pins):
    """Use one verified revision for this LAB listener. Never fall back to loose assets."""
    import base64
    import hashlib
    root = Path(os.environ["GAMMA_OCI_STORE"]).absolute()
    active = os.environ["GAMMA_OCI_ACTIVE"]
    args = [sys.executable, "-E", "-s", str(RUNNER.with_name("demo_addon_install.py")),
            "gamma-active", str(root), "--expected", active, "--resources"]
    report = json.loads(subprocess.run(args, capture_output=True, check=True, timeout=60).stdout)
    if (report["schema"] != "aiops.gamma.assets.v1" or report["active"] != active
            or report["readback"] != "PASS" or report["environment"] != "LAB"
            or report["production_authorized"] is not False or report["action_authorized"] is not False
            or report["resources"].keys() != pins.keys()):
        raise ValueError("unverified NOC bundle")
    assets = {k: base64.b64decode(v, validate=True) for k, v in report["resources"].items()}
    if any(hashlib.sha256(raw).hexdigest() != pins[k] for k, raw in assets.items()):
        raise ValueError("NOC content mismatch")

    def snapshot():
        try:
            if json.loads((root / "state.json").read_bytes())["active"] == active:
                return assets
        except (OSError, KeyError, TypeError, ValueError):
            pass
        raise ValueError("stale NOC bundle")
    return snapshot


class Jobs:
    def __init__(self):
        self.lock = threading.Lock()
        self.state = dict(status="idle")
        history = os.environ.get("GAMMA_OCI_HISTORY")
        self.history = (History(history, (os.environ["GAMMA_OCI_STORE"], os.environ["GAMMA_OCI_CANDIDATE"]))
                        if history else None)

    def comparison(self, meta, report, *, pending=False):
        current = diagnostics(report)
        if not current:
            return {}
        runs = [(meta, current)]
        rows = self.history.list()
        earlier = rows[:LIMIT - 1] if pending else rows[rows.index(meta) + 1:]
        for row in earlier:
            validate_metadata(row)
            if row["campaigns"] != meta["campaigns"]:
                continue
            prior = self.history.read(row["job"])
            if not prior or prior["metadata"] != row:
                raise ValueError("history changed")
            verify_report(prior["report"], row["campaigns"], row["active"], row["revision"])
            runs.append((row, diagnostics(prior["report"])))
        return {"comparison": compare_series(runs)}

    def history_get(self, selection):
        if self.history is None:
            return 403, {"status": "disabled"}
        try:
            if selection == "list":
                return 200, {"history": [validate_metadata(row) for row in self.history.list()]}
            if not re.fullmatch(r"[a-f0-9]{24}", selection):
                return 400, {"status": "invalid_job"}
            record = self.history.read(selection)
            if record is None:
                return 404, {"status": "not_found"}
            meta = validate_metadata(record["metadata"])
            verify_report(record["report"], meta["campaigns"], meta["active"], meta["revision"])
            record.update(self.comparison(meta, record["report"]))
            return 200, record
        except Exception:
            return 503, {"status": "history_unavailable", "policy": "DENY"}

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
                revision = os.environ["GITHUB_SHA"]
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
                verify_report(report, names, active, revision)
            with self.lock:
                if self.history is not None:
                    metadata = dict(job=self.state["job"], campaigns=list(names), active=active,
                                    revision=revision, completed_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
                    comparison = self.comparison(validate_metadata(metadata), report, pending=True)
                    self.history.save(metadata, report)
                    self.state.update(comparison)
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
            history = headers.get_all("X-Gamma-History", [])
            if len(history) > 1:
                code, value = 400, {"status": "invalid_job"}
            elif history:
                code, value = jobs.history_get(history[0])
            else:
                with jobs.lock:
                    code, value = 200, dict(jobs.state)
        elif (handler.command == "POST" and headers.get("Origin") == origin and headers.get("X-Gamma-Lab") == "offline"
              and headers.get("Content-Length", "0") == "0" and not headers.get("Transfer-Encoding")
              and not headers.get_all("X-Gamma-History", [])):
            selections = headers.get_all("X-Gamma-Campaign", [])
            if len(selections) > 1:
                code, value = 400, {"status": "invalid_campaign"}
            else:
                code, value = jobs.start(selections[0] if selections else "all")
    handler.reply(code, json.dumps(value).encode())
