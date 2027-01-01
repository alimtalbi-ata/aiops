"""Optional synthetic LAB references. Keep historical seed revisions unchanged."""
from enterprise_context import P, ROOT, digest
from enterprise_corpus import version_row


def guides():
    for key, asset, title, text in (
        ("DNS", "DNS-PAR", "DNS failure rate and resolution latency",
         "Comparer le même nom sur deux résolveurs. Si les deux répondent vite, mesurer la connexion séparément."),
        ("TLS", "TLS-PAY", "TLS remaining validity days",
         "Comparer la date et la chaîne du certificat présenté avec le journal de négociation. Une échéance proche ne prouve aucun échec."),
        ("CACHE", "CACHE-PAY", "Cache connection failure rate",
         "Comparer une connexion depuis le service et une sonde témoin. Examiner le chemin client si seule la première échoue."),
        ("SAN", "SANVOL-PAR", "Storage SAN IO latency",
         "Vérifier le mapping du volume. Comparer les files de baie et les délais hôte avant toute attribution au contrôleur."),
    ):
        doc = version_row(dict(id="LAB-GUIDE-"+key, scope=[P+asset], title=title, text=text), 1, 1)
        yield dict(doc, sha256=digest(doc))


# Scope by both CI and metric. Identical metrics can require different checks.
# Only the descriptive guide text enters a check, never the scenario identity.
# The two applications share the service. Avoid naming either as the origin.
SERVICE_TEXT = {
    "CRM_TIMEOUT": "Comparer les délais de connexion et SQL dans les traces du service partagé pour les mêmes identifiants de requête.",
    "PAY_DIRECT_ERROR": "Comparer les statuts HTTP du répartiteur et du service partagé dans les journaux pour les mêmes identifiants de requête.",
}

SCOPED = {
    (ROOT, "request_timeout_rate"): ("SERVICE", "CRM_TIMEOUT"),
    (ROOT, "http_error_rate"): ("SERVICE", "PAY_DIRECT_ERROR"),
    (P+"QUEUE-CRM", "consumer_lag"): ("MESSAGING", "BROKER_BACKLOG"),
    (P+"QUEUE-CRM", "active_consumers"): ("MESSAGING", "BROKER_CONSUMER_FAILURE"),
    (P+"CACHE-PAY", "eviction_rate"): ("APP_DEPENDENCY", "CACHE_EVICTION"),
    (P+"COOLING-PAR", "rack_temperature_celsius"): ("FACILITIES", "COOLING_FAILURE"),
    (P+"LINUX-PAR", "cpu_utilization"): ("COMPUTE", "CPU_SATURATION"),
    (P+"DB-PAY", "lock_wait_ms"): ("DATABASE", "DB_LOCK"),
    (P+"ESXI-PAR", "host_health"): ("COMPUTE", "ESXI_HOST_DOWN"),
    (P+"FW-PAR", "blocked_request_rate"): ("NETWORK", "FIREWALL_DENIAL"),
    (P+"FW-PAR", "session_utilization_pct"): ("NETWORK", "FIREWALL_SESSION_FULL"),
    (P+"K8S-PAR", "unschedulable_pods"): ("KUBERNETES", "K8S_CAPACITY"),
    (P+"LB-PAR", "active_connections"): ("NETWORK", "LB_SATURATION"),
    (P+"LB-PAR", "healthy_backends"): ("NETWORK", "LB_UNHEALTHY"),
    (P+"PDU-PAR", "outlet_power_watts"): ("POWER", "PDU_OUTLET_FAILURE"),
    (P+"POD-PAY", "restart_count_delta"): ("KUBERNETES", "POD_CRASH_LOOP"),
    (P+"POD-PAY", "memory_utilization"): ("KUBERNETES", "POD_MEMORY_PRESSURE"),
    (P+"PSU-PAR", "healthy_power_supplies"): ("POWER", "PSU_REDUNDANCY_LOSS"),
    (P+"REGISTRY-PAR", "pull_error_rate"): ("KUBERNETES", "REGISTRY_PULL_FAILURE"),
    (P+"SANVOL-PAR", "free_bytes"): ("STORAGE", "SAN_CAPACITY"),
    (P+"SANCTRL-PAR", "health_status"): ("STORAGE", "SAN_CONTROLLER_DOWN"),
    (P+"SANFABRIC-PAR", "fc_link_errors"): ("STORAGE", "SAN_FABRIC_FAULT"),
    (P+"SAN-PAR", "active_paths"): ("STORAGE", "SAN_MULTIPATH_DEGRADED"),
    (P+"SANVOL-PAR", "replication_lag_seconds"): ("STORAGE", "SAN_REPLICATION_LAG"),
    (P+"SITEPOWER-PAR", "site_power_available"): ("POWER", "SITE_POWER_LOSS"),
    (P+"UPS-PAR", "battery_health"): ("POWER", "UPS_BATTERY_DEGRADED"),
    (P+"UPS-PAR", "input_power_available"): ("POWER", "UPS_ON_BATTERY"),
    (P+"DB-HR", "replication_lag_s"): ("DATABASE", "DB_REPLICA_LAG"),
    (P+"STORAGE-LYO", "io_wait_ms"): ("STORAGE", "IO_STALL"),
    (P+"WIN-LYO", "memory_utilization"): ("COMPUTE", "MEMORY_PRESSURE"),
    (P+"NAS-LYO", "protocol_latency_ms"): ("STORAGE", "NAS_LATENCY"),
    (P+"NASNODE-LYO", "node_health"): ("STORAGE", "NAS_NODE_FAILURE"),
    (P+"NAS-LYO", "client_probe_ok"): ("STORAGE", "NAS_PROTOCOL_UNAVAILABLE"),
    (P+"NAS-LYO", "quota_free_bytes"): ("STORAGE", "NAS_QUOTA_EXHAUSTION"),
    (P+"NASVOL-LYO", "snapshot_job_state"): ("STORAGE", "NAS_SNAPSHOT_FAILURE"),
    (P+"NEUTRON-LYO", "probe_loss_pct"): ("NETWORK", "NEUTRON_NETWORK_FAILURE"),
    (P+"NOVA-LYO", "service_health"): ("COMPUTE", "NOVA_COMPUTE_DOWN"),
    (P+"OBJENDPOINT-LYO", "http_5xx_rate"): ("STORAGE", "OBJECT_API_ERRORS"),
    (P+"OBJENDPOINT-LYO", "http_403_rate"): ("STORAGE", "OBJECT_AUTH_FAILURE"),
    (P+"OBJPOOL-LYO", "usable_bytes"): ("STORAGE", "OBJECT_CAPACITY"),
    (P+"OBJPOOL-LYO", "replica_health"): ("STORAGE", "OBJECT_REDUNDANCY_LOSS"),
    (P+"OBJBUCKET-LYO", "replication_lag_seconds"): ("STORAGE", "OBJECT_REPLICATION_LAG"),
    (P+"VPN-LYO", "tunnel_availability"): ("NETWORK", "VPN_TUNNEL_LOSS"),
}


def scoped_guidance():
    from gamma_scenario_guides import GUIDES
    rules, docs = {}, []
    for (asset, metric), (family, key) in SCOPED.items():
        text = SERVICE_TEXT.get(key, GUIDES[key])
        rules[asset, metric] = (family, text)
        doc = version_row(dict(id="LAB-CHECK-"+key, scope=[asset],
                               title=family+" "+metric.replace("_", " "), text=text), 1, 1)
        doc["metric"] = metric
        docs.append(dict(doc, sha256=digest(doc)))
    return rules, docs
