"""Offline Evidence adapter primitives; no network or production authority."""
import hashlib
import json
import re
import math

METRICS = {"latency_ms": 100000, "availability": 1, "io_errors": 1000000}
MODULES = {"storage", "novashop"}


def build_observation(module, run_id, metric, value, phase):
    if module not in MODULES or not re.fullmatch(r"RUN-[A-F0-9]{16}", run_id):
        raise ValueError("Invalid synthetic identity")
    if metric not in METRICS or phase not in ("baseline", "incident", "recovery"):
        raise ValueError("Invalid synthetic observation")
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= METRICS[metric]:
        raise ValueError("Invalid synthetic value")
    return {"source": "demo-" + module, "claim": "Modeled synthetic observation",
            "confidence": 0.5, "provenance": {"run_id": run_id, "synthetic": True},
            "payload": {"run_id": run_id, "classification": "MODELED_SYNTHETIC_LAB",
                        "metric": metric, "value": value, "phase": phase}}


def verify_readback(expected, receipt, item):
    digest = hashlib.sha256(json.dumps(expected["payload"], sort_keys=True,
                                      separators=(",", ":")).encode()).hexdigest()
    if (not re.fullmatch(r"EVD-[A-Za-z0-9-]+", receipt.get("evidence_id", ""))
            or item.get("evidence_id") != receipt["evidence_id"]
            or receipt.get("payload_hash") != digest or item.get("payload_hash") != digest
            or item.get("source") != expected["source"]
            or item.get("provenance") != expected["provenance"]
            or item.get("payload") != expected["payload"]):
        raise ValueError("Evidence readback mismatch")
    return {"evidence_id": receipt["evidence_id"], "payload_hash": digest,
            "readback_matches": True, "runtime_qualified": False,
            "production_authorized": False}
