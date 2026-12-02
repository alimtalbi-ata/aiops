"""Reference taxonomy, not observed inventory or vendor integration."""
PLATFORMS = {
    "SAN": {"Dell": ("PowerStore","PowerMax"), "Pure Storage": ("FlashArray",), "Hitachi": ("VSP",), "HPE": ("Alletra","Primera","3PAR")},
    "NAS": {"NetApp": ("ONTAP",), "Dell": ("PowerScale",), "Pure Storage": ("FlashBlade",)},
    "OBJECT": {"Dell": ("ECS","ObjectScale"), "NetApp": ("StorageGRID",), "Pure Storage": ("FlashBlade S3",), "Generic": ("S3 compatible",)}
}
SIGNALS = {
    "SAN": {"PATH_LOSS":"active_paths","LATENCY":"io_latency_ms","CAPACITY":"pool_free_bytes","CONTROLLER_FAILURE":"controller_health","REPLICATION_LAG":"replication_lag_seconds","FABRIC_FAULT":"fc_link_errors"},
    "NAS": {"PROTOCOL_UNAVAILABLE":"client_probe_ok","QUOTA_EXHAUSTION":"quota_free_bytes","NODE_FAILURE":"node_health","LATENCY":"protocol_latency_ms","SNAPSHOT_FAILURE":"snapshot_job_state"},
    "OBJECT": {"API_ERRORS":"http_5xx_rate","CAPACITY":"usable_bytes","REDUNDANCY_LOSS":"replica_health","REPLICATION_LAG":"replication_lag_seconds","AUTH_FAILURE":"http_403_rate"}
}
# Existing enterprise IDs are reused as references, never duplicated in a registry.
CANONICAL_LINKS = {"SAN_PATH_LOSS":"SAN_MULTIPATH_DEGRADED","SAN_LATENCY":"SAN_LATENCY","SAN_CAPACITY":"SAN_CAPACITY","SAN_CONTROLLER_FAILURE":"SAN_CONTROLLER_DOWN",
                   **{f+"_"+i:f+"_"+i for f,incidents in SIGNALS.items() for i in incidents
                      if f!="SAN" or i in ("REPLICATION_LAG","FABRIC_FAULT")}}

def storage_catalog():
    from enterprise_incident_portfolio import get_enterprise_incident
    if set(CANONICAL_LINKS)!={f+"_"+i for f,incidents in SIGNALS.items() for i in incidents}:
        raise ValueError("incomplete storage crosswalk")
    for target in CANONICAL_LINKS.values():
        if get_enterprise_incident(target)["domain"] != "storage":
            raise ValueError("invalid storage crosswalk")
    return {"schema":"storage-reference/v1","inventory_authority":False,
            "platforms":[{"family":f,"vendor":v,"platform":p} for f, vendors in PLATFORMS.items() for v, products in vendors.items() for p in products],
            "incidents":[{"incident_type":f+"_"+i,"family":f,"signal":s,"canonical_incident_type":CANONICAL_LINKS.get(f+"_"+i),"relationship":"RELATED_NOT_EQUIVALENT" if f+"_"+i in CANONICAL_LINKS else "UNMAPPED","maturity":"PLANNED","action_authorized":False,"production_authorized":False,"operational_decision":"DENY"} for f, incidents in SIGNALS.items() for i,s in incidents.items()]}
