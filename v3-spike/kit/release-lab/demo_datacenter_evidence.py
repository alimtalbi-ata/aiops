"""Offline campaign summary, not ingestion of raw signals."""
import re
from demo_campaign_receipt import receipt


def build_campaign_observation(document, run_id):
    if not isinstance(run_id, str) or not re.fullmatch(r"RUN-[A-F0-9]{16}", run_id):
        raise ValueError("Invalid run identity")
    validated = receipt(document)
    return {
        "source": "demo-datacenter",
        "claim": "Modeled synthetic Datacenter campaign summary",
        "confidence": 0.5,
        "provenance": {"run_id": run_id, "synthetic": True},
        "payload": {
            "run_id": run_id,
            "classification": "MODELED_SYNTHETIC_LAB",
            "campaign": "ENTERPRISE_DATACENTER_V3",
            "scenarios": validated["scenarios"],
            "signals": validated["signals"],
            "source_sha256": validated["source_sha256"],
        },
    }
