"""Narrow synthetic-only n8n intake. No execution or generic Core relay."""
import hmac
import json
import re
import threading
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os

FAMILIES = {"VCENTER_API_DOWN", "NAS_PROTOCOL_UNAVAILABLE", "NETWORK_PACKET_LOSS"}
SCENARIO = "N8N-SYNTHETIC-INTAKE"
LOCK = threading.Lock()


def require(ok):
    if not ok:
        raise ValueError("intake contract rejected")


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def normalized(raw):
    obj = json.loads(raw, object_pairs_hook=unique)
    require(type(obj) is dict and set(obj) == {"event_id", "family", "synthetic", "tenant"})
    require(obj["synthetic"] is True and obj["tenant"] == "synthetic-demo")
    require(type(obj["event_id"]) is str and re.fullmatch(r"[A-Z0-9]{1,32}", obj["event_id"]))
    require(type(obj["family"]) is str and obj["family"] in FAMILIES)
    return obj


def core_call(token, method, path, body=None):
    conn = HTTPConnection("core", 810, timeout=8)
    try:
        conn.request(method, path, body=None if body is None else json.dumps(body),
                     headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        response = conn.getresponse()
        data = response.read(1048577)
        require(response.status == 200 and len(data) <= 1048576)
        return json.loads(data)
    finally:
        conn.close()


def admit(raw, call):
    x = normalized(raw)
    external = "N8N-LAB-" + x["family"] + "-" + x["event_id"]
    incident_id = "INC-" + external
    # Core owns the incident and Run; no second store and no execution route.
    # This serializes this single gateway process only, not all Core writers.
    with LOCK:
        incident = call("POST", "/api/incidents", {
            "external_id": external, "title": "Synthetic n8n " + x["family"],
            "severity": "P3", "source": "n8n-lab", "synthetic": True,
            "payload": {"tenant": "synthetic-demo", "family": x["family"], "event_id": x["event_id"]}})
        require(incident["incident_id"] == incident_id and incident["synthetic"] is True)
        run = call("POST", "/api/runs", {"mode": "DEMO", "scenario_id": SCENARIO,
                   "incident_id": incident_id, "idempotency_key": external})
        rid = run["run_id"]
        require(type(rid) is str and re.fullmatch(r"RUN-[A-F0-9]{16}", rid))
        require(run["mode"] == "DEMO" and run["scenario_id"] == SCENARIO)
        saved = call("GET", "/api/runs/" + rid)["run"]
        require(saved["run_id"] == rid and saved["incident_id"] == incident_id
                and saved["mode"] == "DEMO" and saved["scenario_id"] == SCENARIO)
    return {"classification": "V3_N8N_SYNTHETIC_INTAKE_ONLY", "incident_id": incident_id,
            "run_id": rid, "core_status": saved["status"], "execution_submitted": False,
            "action_authorized": False, "production_authorized": False}


def handler(intake_token, call, audit=None):
    require(re.fullmatch(r"[a-f0-9]{64}", intake_token))
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, body):
            raw = json.dumps(body, separators=(",", ":")).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/health":
                self.reply(200, {"status": "ok", "production_authorized": False})
            else:
                self.reply(403, {"production_authorized": False})

        def do_POST(self):
            self.connection.settimeout(8)
            auth = self.headers.get_all("Authorization")
            if self.path != "/v3/lab/incident" or not auth or len(auth) != 1 or not hmac.compare_digest(auth[0], "Bearer " + intake_token):
                self.reply(403, {"production_authorized": False})
                return
            try:
                require(self.headers.get_all("Content-Type") == ["application/json"])
                require(self.headers.get_all("Transfer-Encoding") is None)
                lengths = self.headers.get_all("Content-Length")
                require(lengths is not None and len(lengths) == 1 and re.fullmatch(r"[1-9][0-9]{0,3}", lengths[0]))
                length = int(lengths[0])
                require(length <= 4096)
                raw = self.rfile.read(length)
                require(len(raw) == length)
                normalized(raw)
            except Exception:
                self.reply(400, {"production_authorized": False})
                return
            try:
                result = admit(raw, call)
            except Exception:
                # A partial Core intake may exist. Never resubmit automatically.
                self.reply(503, {"state": "UNKNOWN_BLOCKED", "production_authorized": False})
                return
            self.reply(200, result)
            if audit is not None:
                audit(result)
    return Handler


if __name__ == "__main__":
    require(os.environ.get("AIOPS_V3_N8N_SYNTHETIC_LAB") == "1" and os.getuid() != 0)
    intake = os.environ["V3_N8N_INTAKE_TOKEN"]
    core = os.environ["V3_LAB_TOKEN"]
    require(re.fullmatch(r"[a-f0-9]{64}", core) and core != intake)
    def receipt(result):
        # Only the bounded synthetic receipt, never headers, credentials, or raw inputs.
        print("V3_N8N_GATEWAY_RECEIPT " + json.dumps(result, sort_keys=True), flush=True)
    ThreadingHTTPServer(("0.0.0.0", 8188), handler(intake, lambda *args: core_call(core, *args), receipt)).serve_forever()
