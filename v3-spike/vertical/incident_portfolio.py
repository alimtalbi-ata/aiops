"""Discovery metadata only: catalog entries never grant execution authority."""
from dataclasses import dataclass, asdict

@dataclass(frozen=True)
class IncidentType:
    domain: str
    asset_type: str
    signal: str
    candidate: str
    verification: str
    maturity: str = "PLANNED"

CATALOG = {
    "HTTP_LATENCY": IncidentType("application","HTTP_SERVICE","http_latency_ms","RESET_LAB_HTTP_DELAY","fresh_http_requests","HISTORICAL_PARTIAL"),
    "DNS_SERVFAIL": IncidentType("network","DNS_SERVICE","dns_failure_rate","RESET_LAB_DNS_FIXTURE","fresh_dns_probes","COMPONENT"),
    "CPU_SATURATION": IncidentType("system","HOST","cpu_utilization","STOP_LAB_CPU_LOAD","fresh_cpu_and_service_probes"),
    "DISK_CAPACITY": IncidentType("storage","FILESYSTEM","free_bytes","REMOVE_LAB_FIXTURE_FILES","fresh_free_bytes"),
    "DB_CONNECTION_SATURATION": IncidentType("database","SQL_DATABASE","active_connections","RELEASE_LAB_CONNECTIONS","fresh_sql_probes"),
    "K8S_CRASHLOOP": IncidentType("kubernetes","DEPLOYMENT","restart_count","RESTORE_LAB_DEPLOYMENT","fresh_readiness_and_requests"),
    "QUEUE_BACKLOG": IncidentType("messaging","MESSAGE_QUEUE","queue_depth","RESUME_LAB_CONSUMER","fresh_depth_and_delivery"),
    "DEPENDENCY_UNAVAILABLE": IncidentType("infrastructure","SERVICE_DEPENDENCY","health_status","RESTORE_LAB_DEPENDENCY","fresh_dependency_health"),
}

def list_incident_types(domain=None):
    return [{"incident_type": key, **asdict(item), "action_authorized": False,
             "production_authorized": False, "operational_decision": "DENY"}
            for key,item in sorted(CATALOG.items()) if domain is None or item.domain == domain]

def get_incident_type(incident_type):
    if incident_type not in CATALOG:
        raise ValueError("unknown incident type")
    return next(row for row in list_incident_types() if row["incident_type"] == incident_type)
