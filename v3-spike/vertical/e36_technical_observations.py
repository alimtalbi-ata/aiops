"""Bounded technical observations from verified LAB evidence."""

import math
import re

from enterprise_context import digest, normalize
from statistics import median
from e36_context_budget import canonical


def extract(item, reference, *, resource=None):
    if (
        item.get("classification") != "SYNTHETIC_E36_CONTEXT"
        or item.get("status") != "VERIFIED"
        or item.get("integrity_verified") is not True
        or item.get("production_authorized") is not False
        or item.get("operational_decision") != "DENY"
    ):
        raise ValueError("unverified technical evidence")

    for key in ("run_id", "evidence_id", "payload_hash"):
        if item.get(key) != reference.get(key):
            raise ValueError("technical evidence binding mismatch")

    payload = item.get("payload")

    if type(payload) is not dict:
        raise ValueError("invalid technical payload")

    if (
        digest(payload) != item["payload_hash"]
        or len(canonical(payload)) != item["total_bytes"]
    ):
        raise ValueError("technical evidence integrity mismatch")

    signal = payload.get("signal")

    if signal is None:
        return None

    if type(signal) is not dict:
        raise ValueError("invalid technical signal")

    if (
        payload.get("run_id") != reference["run_id"]
        or payload.get("incident_id") != reference["incident_id"]
    ):
        raise ValueError("technical incident binding mismatch")

    if resource is None:
        # Compatibility with isolated extractor fixtures only.
        if digest(signal) != reference.get("signal_sha256"):
            raise ValueError("technical signal hash mismatch")
    else:
        from enterprise_historical_correlation import reconstruct

        if (
            signal.get("sha256") != reference.get("signal_sha256")
            or signal.get("event_id") != reference.get("event_id")
            or payload.get("resource") != resource
        ):
            raise ValueError("native signal binding mismatch")

        reconstructed = reconstruct(signal, resource)

        if reconstructed["resource"] != resource:
            raise ValueError("native resource mismatch")

        if signal.get("enterprise", {}).get("occurred_at") != reference.get("occurred_at"):
            raise ValueError("native timestamp mismatch")

    source = signal.get("source")

    if source != reference.get("source"):
        raise ValueError("technical source mismatch")

    observation = signal.get("observation")

    if observation is None:
        return None

    if type(observation) is not dict:
        raise ValueError("invalid technical observation")

    if observation.get("metric") != "latency_ms":
        return None

    if (
        set(observation) != {"metric", "phase", "value"}
        or not isinstance(source, str)
        or not source.startswith("metric:")
    ):
        raise ValueError("invalid latency observation")

    phase = observation["phase"]
    value = observation["value"]

    if phase not in ("baseline", "incident", "recovery"):
        return None

    if (
        type(value) not in (int, float)
        or not 0 < value <= 86400000
        or not math.isfinite(value)
    ):
        raise ValueError("invalid latency value")

    enterprise = signal.get("enterprise", {})

    if type(enterprise) is not dict:
        raise ValueError("invalid enterprise observation")

    measurement_verified = False

    if "measurement" in enterprise:
        scope = normalize(enterprise, "metric")
        samples = scope["measurement"]["samples_ms"]

        if value != round(median(samples), 3):
            raise ValueError("E36 measured median mismatch")

        measurement_verified = True

    return {
        "measurement_verified": measurement_verified,
        "evidence_id": item["evidence_id"],
        "metric": "latency_ms",
        "phase": phase,
        "value": value,
        "unit": "ms",
        "classification": "SYNTHETIC_REPORTED_MEASUREMENT",
        "causality_established": False
    }


def extract_native(item, reference, *, resource):
    """Runtime entry point: require original ingestion provenance."""
    if (
        not isinstance(resource, str)
        or not re.fullmatch(r"NODE-CI-[A-Z0-9-]{1,80}", resource)
        or not isinstance(reference.get("event_id"), str)
        or not isinstance(reference.get("occurred_at"), str)
        or not isinstance(reference.get("signal_sha256"), str)
        or not re.fullmatch(r"[a-f0-9]{64}", reference["signal_sha256"])
    ):
        raise ValueError("invalid native observation reference")

    return extract(item, reference, resource=resource)
