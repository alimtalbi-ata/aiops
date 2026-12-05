"""Generate bounded LAB inputs for the existing AIOPS ingestion adapter.

This emitter runs a disposable loopback HTTP fixture. Values are measured;
messages and faults belong to the simulation. It calls no AIOPS or AI API,
executes no playbook, and never gives permission to act.
"""
from argparse import ArgumentParser
import ast
from contextlib import contextmanager
from datetime import datetime, timezone
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import re
from statistics import median
from threading import Thread
from time import perf_counter_ns, sleep
from uuid import uuid4

CATALOG_SCENARIO = "CACHE_CONNECTION_FAILURE"
# These are test variants of one catalog entry, never new scenario IDs.
VARIANTS = ("dependency-unavailable", "conflicting-evidence")


def declared(path, name):
    """Read the repository's static catalog data without importing its runtime."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    values = [node.value for node in tree.body if isinstance(node, ast.Assign)
              and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)]
    if len(values) != 1:
        raise ValueError(f"catalog field missing or repeated: {name}")
    return ast.literal_eval(values[0])


def canonical_asset(repo_root):
    vertical = repo_root / "v3-spike" / "vertical"
    roots = declared(vertical / "dependency_component_archive.py", "ROOTS")
    catalog = declared(vertical / "enterprise_catalog_v2.py", "SCENARIOS")
    if type(roots) is not dict or CATALOG_SCENARIO not in roots:
        raise ValueError("the E32 scenario is not present in the existing catalog")
    seed = (repo_root / "v3-spike" / "kit" / "poc-seed-expanded.sql").read_text(encoding="utf-8")
    nodes = set(re.findall(r"^\s*\('([A-Z0-9-]+)','[a-z_]+',", seed, flags=re.MULTILINE))
    for scenario_id, root in roots.items():
        rows = [row for row in catalog if row[0] == scenario_id]
        if len(rows) != 1 or "NODE-CI-ENT-" + rows[0][1] != root or root not in nodes:
            raise ValueError(f"E32 and Twin disagree for {scenario_id}")
    return roots[CATALOG_SCENARIO]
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


def collect(case, repo_root):
    if case not in VARIANTS:
        raise ValueError("unrecognized fixture")
    asset = canonical_asset(repo_root)
    trace = uuid4().hex
    rows, phases = [], {}
    def row(kind, source, when, phase):
        return {"id": f"lab-{trace}-{len(rows)}", "kind": kind, "source": source,
                "resource": asset, "tenant": "synthetic-demo", "synthetic": True,
                "severity": "critical" if phase == "incident" else "warning",
                "enterprise": {"occurred_at": when, "asset_id": asset}}
    with local_fixture(case) as (port, state):
        ordered = ("baseline", "incident", "recovery") if case == VARIANTS[0] else ("baseline", "incident")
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
    return {"scenario_id": CATALOG_SCENARIO, "fixture_variant": case, "asset_id": asset,
            "fixture_trace": trace, "phase_observations": phases,
            "records": rows, "policy": POLICY.copy(),
            "fixture_reset_by_driver": case == VARIANTS[0],
            "ai_called": False, "workflow_executed": False}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("case", choices=VARIANTS)
    cli.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[3])
    args = cli.parse_args()
    print(json.dumps(collect(args.case, args.repo_root), indent=2, sort_keys=True))
