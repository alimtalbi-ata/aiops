"""One-shot LAB review. Only --publish writes the two canonical DEMO batches."""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request

from ai_runtime import AdvisoryRuntime
from dual_model_advisory import DGX_ENDPOINT, DGX_MODEL, NoRedirect, strict_json
from enterprise_clock import EnterpriseClock, model
from enterprise_context import digest
from enterprise_scenarios import batches
from ingestion_demo import ingest

ORIGIN = "http://127.0.0.1:18080"
CONTAINER = "v3-lab-enterprise-gamma-1"
CORRELATION = "enterprise-correlation/"


def require(condition, stage):
    if not condition:
        raise ValueError(stage)


def api(path, payload=None):
    raw = None if payload is None else json.dumps(payload, separators=(",", ":")).encode()
    require(raw is None or len(raw) <= 4096, "GAMMA body limit")
    request = Request(ORIGIN + "/api/v1/" + path, data=raw,
                      headers={"Origin": ORIGIN, "Content-Type": "application/json"})
    print("GAMMA", path, flush=True)
    with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=390 if path == CORRELATION + "ai-review" else 40) as response:
        data = response.read(1048577)
    require(len(data) <= 1048576, "oversized GAMMA response")
    return strict_json(data)


def scenarios():
    return [next(b for b in batches(model(tick))
                 if b[0]["enterprise"]["scenario"]["scenario_id"] == name)
            for tick, name in [(1, "DISK_FULL"), (2, "DB_LOCK")]]


def catalogue():
    data = api("incident-catalog")
    require(data["classification"] == "SYNTHETIC_GAMMA_INCIDENT_CATALOG"
            and data["production_authorized"] is False and data["operational_decision"] == "DENY"
            and data["truncated"] is False, "unverified or truncated catalogue")
    items = data["items"]
    require(all(i["mode"] == "DEMO" for i in items), "non-DEMO catalogue")
    return {i["incident_id"]: i["run_id"] for i in items}


def trial(runtime, publish, *, server_pair=False):
    import rag_model_advisory  # Check runtime dependencies before any publication.
    pair = scenarios()
    expected = ["INC-CI-INGEST-" + digest(ingest(b)["incidents"][0])[:32] for b in pair]
    known = catalogue()
    payload = {"scenario_pair":"DISK_FULL_DB_LOCK"} if server_pair else {"records": pair[0]+pair[1], "window_seconds": 120}
    preview = api(CORRELATION + "preview", payload)
    require(preview["classification"] == "SYNTHETIC_TEMPORAL_CORRELATION_PREVIEW"
            and preview["production_authorized"] is False and preview["operational_decision"] == "DENY"
            and preview["candidate_count"] == 1
            and preview["candidates"][0]["dependency_resource"] == pair[0][0]["resource"]
            and preview["candidates"][0]["dependent_resource"] == pair[1][0]["resource"],
            "missing storage to database dependency")
    print("DISK_FULL -> DB_LOCK preview OK", flush=True)
    require(len(known) + len(set(expected)-known.keys()) <= 50, "catalogue capacity")
    for iid, batch in zip(expected, pair):
        if iid in known:
            continue
        require(publish, "missing scenarios, explicit --publish required")
        result = api("ingest/create", batch)
        run = result["core"]["run"]
        require(result["production_authorized"] is False and run["mode"] == "DEMO"
                and run["incident_id"] == iid and len(result["stored_evidence"]) == len(batch),
                "publication binding")
        print("DEMO", iid, run["run_id"], flush=True)
        known[iid] = run["run_id"]
    observed = catalogue()
    ids = sorted(known[i] for i in expected)
    require(all(observed.get(i) == known[i] for i in expected) and len(set(ids)) == 2,
            "catalogue readback")
    print("catalogue", ids, flush=True)

    def history():
        data = api(CORRELATION + "historical", {"run_ids": ids, "window_seconds": 120})
        require(data["run_ids"] == ids and data["verified_evidence_count"] == 8
                and data["graph_sha256"] == preview["graph_sha256"]
                and data["candidates"] == preview["candidates"]
                and [[s["sha256"] for s in g["signals"]] for g in data["groups"]] ==
                    [[s["sha256"] for s in g["signals"]] for g in preview["groups"]],
                "historical evidence mismatch")
        return data

    result = runtime.execute(history)
    decision = runtime.ledger.read_decision(result["review_id"])["decision"]
    require(decision["receipt_sha256"] == result["receipt_sha256"]
            and decision["run_ids"] == ids and decision["action_authorized"] is False
            and decision["operational_decision"] == "DENY", "decision readback")
    print(result["review_id"], result["receipt_sha256"], decision["state"], "DENY")
    calls = result["assessment"]["invocations"]
    for call in calls:
        answer = decision[call["role"].lower()]
        print(call["role"], call["model"], call["status"], call["latency_ms"],
              answer and answer["verdict"], "backup" if "dgx_attempt" in call else "primary")
    require([c["role"] for c in calls] == ["ANALYST", "CRITIC"]
            and all(c["status"] == "VALIDATED" for c in calls),
            "incomplete dual review, inspect verdicts")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.inside:
        with tempfile.TemporaryDirectory() as root:
            providers = {r: {"endpoint": DGX_ENDPOINT, "model": DGX_MODEL} for r in ("analyst","critic")}
            runtime = AdvisoryRuntime(EnterpriseClock(root), providers)
            require(runtime.router is not None, "fallback disabled")
            trial(runtime, args.publish)
        return
    docker = ["docker", "--context", "rootless"]
    info = subprocess.check_output(docker + ["inspect", "--format",
        "{{.Id}} {{.Image}} {{.State.Running}}", CONTAINER], text=True).split()
    require(len(info) == 3 and info[2] == "true" and re.fullmatch("[a-f0-9]{64}", info[0])
            and re.fullmatch("sha256:[a-f0-9]{64}", info[1]), "live GAMMA required")
    command = docker + ["run", "--rm", "--pull=never", "--read-only", "--user", "1000:1000",
        "--cap-drop=ALL", "--security-opt=no-new-privileges", "--network=container:"+info[0],
        "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
        "--mount", "type=bind,src="+str(Path(__file__).resolve().parent)+",dst=/candidate,readonly",
        "-e", "AIOPS_V3_GAMMA_CONTAINER_LAB=1", "-e", "AIOPS_V3_GAMMA_DGX_LAB=1",
        "-e", "AIOPS_V3_GAMMA_DGX_FALLBACK_LAB=1", "--entrypoint", "python",
        info[1], "-E", "-B", "/candidate/dgx_gamma_trial.py", "--inside"]
    raise SystemExit(subprocess.run(command + (["--publish"] if args.publish else [])).returncode)


if __name__ == "__main__":
    main()
