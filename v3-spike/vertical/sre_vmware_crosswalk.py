"""Offline discovery mapping, not a collector or an Evidence producer."""
from datacenter_incident_catalog import ROWS

SIGNALS = {
    "VCENTER_API_DOWN": ("api_health", "api_reachability"),
    "ESXI_HOST_DOWN": ("host_health", "host_heartbeat"),
    "SAN_MULTIPATH_DEGRADED": ("active_paths", "multipath_inventory"),
}

def crosswalk(incident_type):
    if type(incident_type) is not str or incident_type not in SIGNALS:
        raise ValueError("unsupported VMware discovery incident")
    metric, diagnostic = SIGNALS[incident_type]
    matches = [r for r in ROWS if r[0] == incident_type]
    if len(matches) != 1 or matches[0][3] != metric:
        raise ValueError("incident catalog mismatch")
    return {"incident_type": incident_type, "asset_type": matches[0][2],
            "signal": metric, "diagnostic_family": diagnostic,
            "classification": "DISCOVERY_ONLY", "observed_evidence": False,
            "action_authorized": False, "production_authorized": False,
            "operational_decision": "DENY"}
