"""Read-only LAB triage. No reference answer, model response or execution interface."""
from datetime import datetime
import math

from enterprise_context import P
from gamma_lab_guides import scoped_guidance
from gamma_scenario_guides import GUIDES

# Additional explicit scopes for this workflow only. Preserve historical E25 replay.
EXTRA = {
    (P+"SANVOL-PAR", "io_latency_ms"): "SAN_LATENCY",
    (P+"DNS-PAR", "dns_failure_rate"): "DNS_FAILURE",
    (P+"DNS-PAR", "resolution_latency_ms"): "DNS_HIGH_LATENCY",
    (P+"TLS-PAY", "remaining_validity_days"): "TLS_EXPIRY",
    (P+"CACHE-PAY", "connection_failure_rate"): "CACHE_CONNECTION_FAILURE",
    (P+"BACKUP-LYO", "failed_backup_jobs"): "BACKUP_FAILURE",
    (P+"OBJECT-LYO", "request_error_rate"): "OBJECT_STORAGE_ERRORS",
}
# Only the declared unit and adverse direction are in scope. No learned thresholds.
CONTRACT = {
    ("binary", -1): "host_health service_health input_power_available site_power_available "
                    "health_status client_probe_ok node_health snapshot_job_state replica_health",
    ("percent", -1): "battery_health tunnel_availability",
    ("count", -1): "active_paths healthy_power_supplies healthy_backends active_consumers",
    ("watts", -1): "outlet_power_watts",
    ("days", -1): "remaining_validity_days",
    ("bytes", -1): "quota_free_bytes usable_bytes free_bytes",
    ("ms", 1): "io_latency_ms protocol_latency_ms resolution_latency_ms",
    ("seconds", 1): "replication_lag_seconds",
    ("celsius", 1): "rack_temperature_celsius",
    ("messages", 1): "consumer_lag",
    ("count_per_minute", 1): "eviction_rate",
    ("count", 1): "active_connections fc_link_errors unschedulable_pods restart_count_delta failed_backup_jobs",
    ("percent", 1): "probe_loss_pct session_utilization_pct http_5xx_rate http_403_rate pull_error_rate "
                    "dns_failure_rate blocked_request_rate request_error_rate connection_failure_rate memory_utilization",
}
UNITS = {metric: key for key, names in CONTRACT.items() for metric in names.split()}


def plausible(value, unit):
    if type(value) not in (int, float) or not -1e20 < value < 1e20 or not math.isfinite(value):
        return False
    if unit == "binary":
        return value in (0, 1)
    if unit == "percent":
        return 0 <= value <= 100
    if unit in ("count", "messages", "bytes"):
        return value >= 0 and int(value) == value
    return unit in ("celsius", "days") or value >= 0


def recommend(asset, signals):
    """Call only on verified, single-asset windows. Never treat a change as causation."""
    abstain = {"state": "ABSTAIN", "guide": None}
    manual = {"state": "MANUAL", "guide": None}
    if not isinstance(signals, dict) or not all(isinstance(s, dict) for s in signals.values()):
        return abstain
    by_phase = {s["phase"]: s for s in signals.values() if s.get("phase") in ("baseline", "incident")}
    if len(by_phase) != 2 or sum(s.get("phase") in ("baseline", "incident") for s in signals.values()) != 2:
        return abstain
    a, b = by_phase["baseline"], by_phase["incident"]
    metric, unit = a.get("metric"), a.get("unit")
    if (not isinstance(metric, str) or not metric or metric != b.get("metric")
            or not isinstance(unit, str) or not unit or unit != b.get("unit")):
        return abstain
    if not all(plausible(p.get("value"), unit) for p in (a, b)):
        return abstain
    try:
        if not (a["at"].endswith("Z") and b["at"].endswith("Z")
                and datetime.fromisoformat(a["at"]) < datetime.fromisoformat(b["at"])):
            return abstain
    except (AttributeError, KeyError, TypeError, ValueError):
        return abstain
    if metric not in UNITS or not isinstance(asset, str):
        return manual
    required, direction = UNITS[metric]
    if required != unit or (b["value"] - a["value"]) * direction <= 0:
        return abstain
    key = asset, metric
    if key in EXTRA:
        return {"state": "SRE_GUIDE", "guide": GUIDES[EXTRA[key]]}
    rule = scoped_guidance()[0].get(key)
    return {"state": "SRE_GUIDE", "guide": rule[1]} if rule else manual
