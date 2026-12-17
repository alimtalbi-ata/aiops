"""Shared multidomain component qualification; never a product action gate."""
import itertools
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from enterprise_incident_portfolio import get_enterprise_incident
from lab_cpu_fixture import cpu_campaign
from lab_capacity_fixtures import storage_campaign, sql_campaign

FIXTURES = (
    ("CPU_SATURATION", "LAB_BOUNDED_PROCESS_PROXY", cpu_campaign),
    ("DISK_CAPACITY", "LAB_LOGICAL_QUOTA", storage_campaign),
    ("DB_CONNECTION_SATURATION", "LAB_SIMULATED_POOL", sql_campaign),
)

def validate(incident_type, classification, restore, receipt):
    if (type(restore) is not bool or receipt["incident_type"] != incident_type
            or receipt["classification"] != classification
            or receipt["production_authorized"] is not False
            or type(receipt["worker_executions"]) is not int
            or receipt["worker_executions"] != 0):
        raise ValueError("unverified component identity or authority")
    baseline, fault, after = (receipt[key] for key in ("baseline", "incident", "after"))
    if incident_type == "CPU_SATURATION":
        if receipt["cpu_saturation_attested"] is not False:
            raise ValueError("CPU proxy is not saturation evidence")
        good = (baseline["load_process_active"] is False
                and fault["load_process_active"] is True
                and after["load_process_active"] is not restore)
    elif incident_type == "DISK_CAPACITY":
        for row in (baseline, fault, after):
            if (row["quota_bytes"] != 65536 or row["used_bytes"] + row["free_bytes"] != row["quota_bytes"]
                    or not 0 <= row["used_bytes"] <= row["quota_bytes"]):
                raise ValueError("invalid logical quota")
        good = (baseline["free_bytes"] == 65536 and fault["free_bytes"] == 4096
                and after["free_bytes"] == (65536 if restore else 4096))
    elif incident_type == "DB_CONNECTION_SATURATION":
        good = (baseline["active_connections"] == 0 and baseline["query_ok"] is True
                and fault["active_connections"] == 3 and fault["query_ok"] is False
                and after["active_connections"] == (0 if restore else 3)
                and after["query_ok"] is restore)
    else:
        raise ValueError("unregistered fixture")
    expected = "RECOVERED" if restore else "NOT_RECOVERED"
    if not good or receipt["verdict"] != expected:
        raise ValueError("component probe disagrees with verdict")
    return expected

def campaign():
    scenarios = []
    for pattern in itertools.product((False, True), repeat=len(FIXTURES)):
        started = time.monotonic()
        # Independent bounded fixtures; concurrent execution is not shared
        # product ingestion, a common causal incident, or Worker execution.
        with ThreadPoolExecutor(max_workers=len(FIXTURES)) as pool:
            futures = [pool.submit(fn, restore) for (_, _, fn), restore in zip(FIXTURES, pattern)]
            receipts = [f.result(timeout=10) for f in futures]
        results = []
        for (kind, classification, _), restore, receipt in zip(FIXTURES, pattern, receipts):
            catalog = get_enterprise_incident(kind)
            verdict = validate(kind, classification, restore, receipt)
            results.append({"incident_type": kind, "domain": catalog["domain"],
                            "expected_recovery": restore, "verdict": verdict, "receipt": receipt})
        scenarios.append({"pattern": list(pattern), "components": results,
                          "elapsed_ms": round((time.monotonic()-started)*1000,3)})
    components = [row for s in scenarios for row in s["components"]]
    return {"classification": "V3_MULTIDOMAIN_COMPONENT_CAMPAIGN",
            "result": "PASS_COMPONENT_ONLY", "patterns": len(scenarios),
            "component_runs": len(components),
            "recovered": sum(r["verdict"]=="RECOVERED" for r in components),
            "not_recovered": sum(r["verdict"]=="NOT_RECOVERED" for r in components),
            "product_core_evidence": "NOT_RUN", "real_ai": "NOT_RUN", "policy_worker": "NOT_RUN",
            "learn": "NOT_RUN", "production_authorized": False, "scenarios": scenarios}

if __name__ == "__main__":
    sha = os.environ.get("GITHUB_SHA", "")
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise ValueError("exact CI checkout SHA required")
    print(json.dumps({**campaign(), "source_sha": sha}, sort_keys=True))
