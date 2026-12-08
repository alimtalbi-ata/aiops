"""Measured local proxies, never vendor connectivity or execution authority.

UDP echo loss, HTTP management endpoint availability, and local share reads
are independent measurements on disposable resources. The catalog labels
express the modeled incident, not proof about actual network/VMware/NAS gear.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import socket
import socketserver
from tempfile import TemporaryDirectory
from threading import Thread, Event
import time
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from uuid import uuid4

from enterprise_incident_portfolio import get_enterprise_incident
from incident_adapter_contract import (
    SCHEMA, LAB_CLASSIFICATION, ADVICE_CLASSIFICATION,
    validate_observation, validate_advice, candidate_for_policy,
)

KINDS = {
    "NETWORK_PACKET_LOSS": "LOOPBACK_UDP_ECHO_PROXY",
    "VCENTER_API_DOWN": "LOOPBACK_HTTP_MANAGEMENT_PROXY",
    "NAS_PROTOCOL_UNAVAILABLE": "TEMP_DIRECTORY_SHARE_READ_PROXY",
}
N = 5


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True, allow_nan=False).encode("ascii")).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class Echo(socketserver.BaseRequestHandler):
    def handle(self):
        payload, sock = self.request
        if not self.server.fault.is_set():
            sock.sendto(payload, self.client_address)


class Management(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/health":
            self.send_error(404)
            return
        failed = self.server.fault.is_set()
        self.send_response(503 if failed else 200)
        self.end_headers()
        self.wfile.write(b"unavailable" if failed else b"healthy")

    def log_message(self, *_):
        pass


class EnterpriseProxy:
    def __init__(self, kind):
        require(kind in KINDS, "unknown proxy")
        self.kind = kind
        self.target_id = uuid4().hex
        self.state = "NEW"
        self.fault = Event()
        self.server = self.thread = self.directory = None
        self.token = uuid4().hex.encode("ascii")

    def __enter__(self):
        require(self.state == "NEW", "proxy cannot reopen")
        if self.kind == "NAS_PROTOCOL_UNAVAILABLE":
            self.directory = TemporaryDirectory(prefix="aiops-share-")
            self.path = Path(self.directory.name) / "fixture"
            self.path.write_bytes(self.token)
        else:
            cls, handler = ((socketserver.UDPServer, Echo) if self.kind == "NETWORK_PACKET_LOSS"
                            else (HTTPServer, Management))
            self.server = cls(("127.0.0.1", 0), handler)
            self.server.fault = self.fault
            self.thread = Thread(target=self.server.serve_forever,
                                 kwargs={"poll_interval": .02}, daemon=True)
            self.thread.start()
        self.state = "BASELINE"
        return self

    def __exit__(self, *_):
        self.state = "CLOSED"
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(2)
        if self.directory is not None:
            self.directory.cleanup()

    def inject(self):
        require(self.state == "BASELINE", "invalid fault transition")
        if self.directory is not None:
            self.path.rename(self.path.with_suffix(".offline"))
        self.fault.set()
        self.state = "FAULT"

    def restore(self, *, target_id):
        require(self.state == "FAULT" and target_id == self.target_id, "foreign or repeated restoration")
        if self.directory is not None:
            self.path.with_suffix(".offline").rename(self.path)
        self.fault.clear()
        self.state = "RESTORED"

    def _sample(self):
        if self.kind == "NETWORK_PACKET_LOSS":
            nonce = uuid4().bytes
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                    client.settimeout(.12)
                    client.connect(self.server.server_address)
                    client.send(nonce)
                    return "SUCCESS" if client.recv(64) == nonce else "INVALID_RESPONSE"
            except socket.timeout:
                return "UNAVAILABLE"
        if self.kind == "VCENTER_API_DOWN":
            host, port = self.server.server_address
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(f"http://{host}:{port}/health", timeout=.5) as response:
                    return "SUCCESS" if response.status == 200 and response.read(32) == b"healthy" else "INVALID_RESPONSE"
            except urllib.error.HTTPError as error:
                try:
                    return "UNAVAILABLE" if error.code == 503 else "INVALID_RESPONSE"
                finally:
                    error.close()
        try:
            return "SUCCESS" if self.path.read_bytes() == self.token else "INVALID_RESPONSE"
        except FileNotFoundError:
            return "UNAVAILABLE"

    def probe(self):
        require(self.state in ("BASELINE", "FAULT", "RESTORED"), "inactive proxy")
        samples = []
        for _ in range(N):
            start = time.monotonic_ns()
            status = self._sample()
            samples.append({"status": status, "elapsed_ns": time.monotonic_ns() - start})
        return {"samples": samples, "observed_at": utc()}


def count(probe, expected=None):
    rows = probe["samples"]
    require(type(rows) is list and len(rows) == N, "sample count")
    for row in rows:
        require(set(row) == {"status", "elapsed_ns"} and row["status"] in
                ("SUCCESS", "UNAVAILABLE", "INVALID_RESPONSE") and
                type(row["elapsed_ns"]) is int and row["elapsed_ns"] > 0, "invalid sample")
    if expected is not None:
        require(all(row["status"] == expected for row in rows), "unexpected measured state")
    return sum(row["status"] == "SUCCESS" for row in rows)


def campaign(kind, *, recover):
    require(type(recover) is bool, "boolean recovery scenario required")
    meta = get_enterprise_incident(kind)
    require(kind in KINDS, "unsupported proxy")
    with EnterpriseProxy(kind) as proxy:
        scope = {"tenant_id": "DEMO-ENTERPRISE", "asset_id": "PROXY-" + proxy.target_id,
                 "run_id": "RUN-" + uuid4().hex}
        start = utc()
        baseline = proxy.probe()
        count(baseline, "SUCCESS")
        proxy.inject()
        fault = proxy.probe()
        count(fault, "UNAVAILABLE")
        # Use the established adapter contract and preserve pre-action boundaries.
        measured = {"baseline": baseline, "fault": fault}
        denied = {"production_authorized": False, "action_authorized": False,
                  "operational_decision": "DENY"}
        observation = {"schema": SCHEMA, "classification": LAB_CLASSIFICATION, **scope,
                       "incident_id": "INC-" + uuid4().hex, "incident_type": kind,
                       "mode": "DEMO", "window_start": start, "window_end": utc(),
                       "evidence": [{"ref_id": "EV-" + name, "sha256": digest(probe),
                                     "observed_at": probe["observed_at"], **scope}
                                    for name, probe in measured.items()], **denied}
        observation["observation_sha256"] = digest(observation)
        obs = validate_observation(observation, **scope, now=datetime.now(timezone.utc))
        # Diagnostic-only measured symptom, not root cause or real LLM inference.
        advice = {"schema": SCHEMA, "classification": ADVICE_CLASSIFICATION,
                  "observation_sha256": obs.observation_sha256, "state": "DIAGNOSIS_ONLY",
                  "hypothesis": "Measured proxy unavailable; cause unknown",
                  "resolution_candidate": None, "evidence_refs": sorted(e.ref_id for e in obs.evidence),
                  **denied}
        advice["advice_sha256"] = digest(advice)
        handoff = candidate_for_policy(obs, validate_advice(advice, obs))
        if recover:
            proxy.restore(target_id=proxy.target_id)
        after = proxy.probe()
        successes = count(after)
        return {"classification": KINDS[kind], "incident_type": kind, "domain": meta["domain"],
                "asset_type": meta["asset_type"], "target_id": proxy.target_id,
                "observation": observation, "advice": advice, "handoff": handoff,
                "baseline": baseline, "fault": fault, "after": after,
                "component_verdict": "RECOVERED" if successes == N else "NOT_RECOVERED",
                "fixture_restoration": int(recover), "worker_executions": 0, "policy_admissions": 0,
                "vendor_connection": False, "ai_inference": False, "root_cause": "UNKNOWN",
                "learn_eligible": False, **denied}


if __name__ == "__main__":
    print(json.dumps({"classification": "MEASURED_PROXY_CAMPAIGN_ONLY",
                      "cases": [campaign(kind, recover=recover) for kind in KINDS
                                for recover in (True, False)]}, sort_keys=True))
