"""Generate bounded LAB inputs for the existing AIOPS ingestion adapter.

This emitter runs a disposable loopback HTTP fixture. Values are measured;
messages and faults belong to the simulation. It calls no AIOPS or AI API,
executes no playbook, and never gives permission to act.
"""
from argparse import ArgumentParser
from contextlib import contextmanager
from datetime import datetime, timezone
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from statistics import median
from threading import Thread
from time import perf_counter_ns, sleep
from uuid import uuid4

ROOT = "NODE-CI-ROOT"
ASSET = "NODE-CI-ENT-ASSET-PAR"
SCENARIOS = ("dependency-unavailable", "conflicting-evidence")
POLICY = {"mode": "DEMO", "action_authorized": False, "production_authorized": False}


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def local_fixture(case):
    state = {"phase": "baseline", "logs": []}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/lab/probe":
                self.send_error(404)
                return
            phase = state["phase"]
            if phase == "incident":
                sleep(0.045)
                code = 503
                if case == "dependency-unavailable":
                    messages = ("dependency connection refused", "local route check passed")
                else:
                    messages = ("dependency connection refused", "local route also unavailable")
            else:
                sleep(0.004)
                code, messages = 200, ("local proxy probe succeeded",)
            for msg in messages:
                state["logs"].append((phase, code, utc(), msg))
            self.send_response(code)
            self.send_header("Content-Length", "3")
            self.end_headers()
            self.wfile.write(b"lab")

        def log_message(self, fmt, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        th = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        th.start()
        try:
            yield server.server_port, state
        finally:
            server.shutdown()
            th.join(timeout=1)


def capture(port):
    series, statuses = [], []
    for _ in range(5):
        con = HTTPConnection("127.0.0.1", port, timeout=1)
        try:
            begin = perf_counter_ns()
            con.request("GET", "/lab/probe", headers={"Connection": "close"})
            resp = con.getresponse()
            resp.read(4)
            series.append(max(0.001, round((perf_counter_ns() - begin) / 1e6, 3)))
            statuses.append(resp.status)
        finally:
            con.close()
    return series, statuses


def collect(case):
    if case not in SCENARIOS:
        raise ValueError("unrecognized fixture")
    trace = uuid4().hex
    rows, phases = [], {}
    def row(kind, source, when, phase):
        return {"id": f"lab-{trace}-{len(rows)}", "kind": kind, "source": source,
                "resource": ROOT, "tenant": "synthetic-demo", "synthetic": True,
                "severity": "critical" if phase == "incident" else "warning",
                "enterprise": {"occurred_at": when, "asset_id": ASSET}}
    with local_fixture(case) as (port, state):
        ordered = ("baseline", "incident", "recovery") if case == SCENARIOS[0] else ("baseline", "incident")
        for phase in ordered:
            # The fixture driver, not AIOPS, changes its own in-process state.
            state["phase"] = phase
            samples, statuses = capture(port)
            if set(statuses) != {503 if phase == "incident" else 200}:
                raise RuntimeError("local fixture contradicted its observed phase")
            phases[phase] = {"http_statuses": statuses, "median_ms": round(median(samples), 3)}
            metric = row("metric", "lab-http-probe", utc(), phase)
            metric["observation"] = {"metric": "latency_ms", "phase": phase, "value": round(median(samples), 3)}
            metric["enterprise"]["measurement"] = {
                "classification": "MEASURED_SYNTHETIC_LAB",
                "method": "HTTP_MONOTONIC_MEDIAN_5", "samples_ms": samples}
            rows.append(metric)
            seen = set()
            for ph, status, ts, msg in state["logs"]:
                if ph != phase or msg in seen:
                    continue
                seen.add(msg)
                log = row("log", "lab-http-proxy", ts, phase)
                log["enterprise"]["message"] = f"LAB fixture trace={trace} phase={ph} http={status}: {msg}"
                rows.append(log)
    return {"scenario": case, "fixture_trace": trace, "phase_observations": phases,
            "records": rows, "policy": POLICY.copy(),
            "fixture_reset_by_driver": case == SCENARIOS[0],
            "ai_called": False, "workflow_executed": False}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("case", choices=SCENARIOS)
    print(json.dumps(collect(cli.parse_args().case), indent=2, sort_keys=True))
