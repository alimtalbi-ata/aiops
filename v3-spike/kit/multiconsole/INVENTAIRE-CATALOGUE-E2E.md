# Annexe : catalogue exhaustif des scénarios existants

Projection réellement exportée depuis [`enterprise_catalog_contract.py`](https://github.com/alimtalbi-ata/aiops/blob/39265404f8097224e9c5250c7755408a150c0c63/v3-spike/vertical/enterprise_catalog_contract.py) au SHA `39265404f8097224e9c5250c7755408a150c0c63` (#1036 brouillon). [Liens canoniques](https://github.com/alimtalbi-ata/aiops/blob/39265404f8097224e9c5250c7755408a150c0c63/v3-spike/vertical/enterprise_scenario_crosswalk.py).

**72 types, 53 catégories d’actif (pas des instances), 14 domaines.** 24 types possèdent un lien V2/V3, 48 n’en ont pas dans cette projection ; « sans lien V2/V3 » ne signifie pas « aucun code » ou « aucun test historique ». 70 `PLANNED`, 1 `COMPONENT`, 1 `HISTORICAL_PARTIAL` sont les libellés de découverte, pas l’état d’intégration de leurs preuves. Un type documenté, un cas modélisé et un Run mesuré ne sont pas interchangeables.

## Couverture par domaine

| Domaine | Types | Avec scénario V2/V3 | Sans lien V2/V3 |
| --- | --- | --- | --- |
| application | 1 | 0 | 1 |
| cache | 2 | 2 | 0 |
| cloud | 10 | 2 | 8 |
| data_protection | 1 | 1 | 0 |
| database | 1 | 0 | 1 |
| infrastructure | 1 | 0 | 1 |
| kubernetes | 5 | 4 | 1 |
| loadbalancing | 4 | 2 | 2 |
| messaging | 2 | 2 | 0 |
| network | 14 | 2 | 12 |
| security | 4 | 4 | 0 |
| storage | 17 | 4 | 13 |
| system | 3 | 0 | 3 |
| virtualization | 7 | 1 | 6 |

## 72 types canoniques

« — » dans la colonne de preuve signifie qu’aucune preuve E2E directe n’est attribuée dans cette édition ; ne pas conclure automatiquement à l’absence. Pour les preuves transverses non promues au rang de type, voir [l’inventaire principal](./INVENTAIRE-E2E.md).

| Type | Domaine | Catégorie d’actif | Signal attendu | Maturité catalogue | Scénario V2/V3 | Preuve directe rattachée | Candidat catalogue (sans autorité) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| HTTP_LATENCY | application | HTTP_SERVICE | http_latency_ms | HISTORICAL_PARTIAL | — | E17 HITL froid + Verify; ancien paquet, 46263538588 | RESET_LAB_HTTP_DELAY |
| CACHE_CONNECTION_FAILURE | cache | CACHE | connection_failure_rate | PLANNED | CACHE_CONNECTION_FAILURE | E32 proxy et IA/Worker source, 47161244115 ; raccord au paquet unifié ouvert | — |
| CACHE_EVICTION | cache | CACHE | eviction_rate | PLANNED | CACHE_EVICTION | — | — |
| CINDER_ATTACH_FAILED | cloud | CINDER_VOLUME | attach_errors | PLANNED | — | — | — |
| CINDER_VOLUME_UNAVAILABLE | cloud | CINDER_VOLUME | volume_health | PLANNED | — | — | — |
| KEYSTONE_API_DOWN | cloud | KEYSTONE | api_health | PLANNED | — | — | — |
| KEYSTONE_AUTH_FAILURE | cloud | KEYSTONE | auth_errors | PLANNED | — | — | — |
| NEUTRON_AGENT_DOWN | cloud | NEUTRON_AGENT | agent_health | PLANNED | — | — | — |
| NEUTRON_NETWORK_FAILURE | cloud | VIRTUAL_NETWORK | probe_loss_pct | PLANNED | NEUTRON_NETWORK_FAILURE | — | — |
| NEUTRON_PORT_DOWN | cloud | VIRTUAL_PORT | port_status | PLANNED | — | — | — |
| NOVA_COMPUTE_DOWN | cloud | NOVA_COMPUTE | service_health | PLANNED | NOVA_COMPUTE_DOWN | — | — |
| NOVA_INSTANCE_ERROR | cloud | CLOUD_INSTANCE | vm_state | PLANNED | — | — | — |
| NOVA_SCHEDULING_FAILED | cloud | NOVA_SCHEDULER | schedule_errors | PLANNED | — | — | — |
| BACKUP_FAILURE | data_protection | BACKUP_SERVICE | failed_backup_jobs | PLANNED | BACKUP_FAILURE | — | — |
| DB_CONNECTION_SATURATION | database | SQL_DATABASE | active_connections | PLANNED | — | — | RELEASE_LAB_CONNECTIONS |
| DEPENDENCY_UNAVAILABLE | infrastructure | SERVICE_DEPENDENCY | health_status | PLANNED | — | — | RESTORE_LAB_DEPENDENCY |
| K8S_CRASHLOOP | kubernetes | DEPLOYMENT | restart_count | PLANNED | POD_CRASH_LOOP | — | RESTORE_LAB_DEPLOYMENT |
| K8S_NODE_NOT_READY | kubernetes | K8S_NODE | node_ready | PLANNED | — | — | — |
| K8S_UNSCHEDULABLE | kubernetes | DEPLOYMENT | unschedulable_pods | PLANNED | K8S_CAPACITY | — | — |
| POD_MEMORY_PRESSURE | kubernetes | CONTAINER | memory_utilization | PLANNED | POD_MEMORY_PRESSURE | — | — |
| REGISTRY_PULL_FAILURE | kubernetes | REGISTRY | pull_error_rate | PLANNED | REGISTRY_PULL_FAILURE | — | — |
| LB_BACKEND_DOWN | loadbalancing | LB_BACKEND | health_status | PLANNED | — | — | — |
| LB_POOL_DEGRADED | loadbalancing | LB_POOL | healthy_members | PLANNED | LB_UNHEALTHY | — | — |
| LB_SATURATION | loadbalancing | LOAD_BALANCER | active_connections | PLANNED | LB_SATURATION | — | — |
| LB_TLS_FAILURE | loadbalancing | LOAD_BALANCER | tls_errors | PLANNED | — | — | — |
| BROKER_CONSUMER_FAILURE | messaging | MESSAGE_BROKER | active_consumers | PLANNED | BROKER_CONSUMER_FAILURE | E32 proxy et IA/Worker source, 47161244115 ; raccord au paquet unifié ouvert | — |
| QUEUE_BACKLOG | messaging | MESSAGE_QUEUE | queue_depth | PLANNED | BROKER_BACKLOG | — | RESUME_LAB_CONSUMER |
| BGP_SESSION_DOWN | network | ROUTER | bgp_state | PLANNED | — | — | — |
| DHCP_POOL_EXHAUSTION | network | DHCP_POOL | free_leases | PLANNED | — | — | — |
| DHCP_SERVICE_DOWN | network | DHCP_SERVICE | service_health | PLANNED | — | — | — |
| DNS_HIGH_LATENCY | network | DNS_SERVICE | resolution_latency_ms | PLANNED | DNS_HIGH_LATENCY | — | — |
| DNS_SERVFAIL | network | DNS_SERVICE | dns_failure_rate | COMPONENT | DNS_FAILURE | maturité COMPONENT ; ne pas assimiler DNS_FAILURE modélisé à une rémédiation | RESET_LAB_DNS_FIXTURE |
| NETWORK_PACKET_LOSS | network | NETWORK_LINK | loss_pct | PLANNED | — | Proxy Enterprise froid historique 47369546120 | — |
| OSPF_NEIGHBOR_DOWN | network | ROUTER | ospf_state | PLANNED | — | — | — |
| SWITCH_CONGESTION | network | SWITCH_PORT | utilization_pct | PLANNED | — | — | — |
| SWITCH_CRC_ERRORS | network | SWITCH_PORT | crc_errors | PLANNED | — | — | — |
| SWITCH_LOOP | network | SWITCH | stp_changes | PLANNED | — | — | — |
| SWITCH_PORT_DOWN | network | SWITCH_PORT | oper_status | PLANNED | — | — | — |
| VLAN_CONFIGURATION_MISMATCH | network | VLAN | vlan_mismatch_count | PLANNED | — | — | — |
| VXLAN_TUNNEL_DOWN | network | VXLAN_TUNNEL | tunnel_state | PLANNED | — | — | — |
| WAN_LATENCY | network | WAN_LINK | rtt_ms | PLANNED | — | — | — |
| FIREWALL_FLOW_DENIED | security | FIREWALL | denied_flows | PLANNED | FIREWALL_DENIAL | — | — |
| FIREWALL_SESSION_FULL | security | FIREWALL | session_utilization_pct | PLANNED | FIREWALL_SESSION_FULL | — | — |
| TLS_EXPIRY | security | CERTIFICATE | remaining_validity_days | PLANNED | TLS_EXPIRY | — | — |
| VPN_TUNNEL_DOWN | security | VPN_TUNNEL | tunnel_state | PLANNED | VPN_TUNNEL_LOSS | — | — |
| DISK_CAPACITY | storage | FILESYSTEM | free_bytes | PLANNED | — | — | REMOVE_LAB_FIXTURE_FILES |
| NAS_LATENCY | storage | NAS_SHARE | protocol_latency_ms | PLANNED | — | — | — |
| NAS_NODE_FAILURE | storage | NAS_NODE | node_health | PLANNED | — | — | — |
| NAS_PROTOCOL_UNAVAILABLE | storage | NAS_SHARE | client_probe_ok | PLANNED | — | Proxy Enterprise froid historique 47369546120 ; pas NAS_QUOTA_EXHAUSTION | — |
| NAS_QUOTA_EXHAUSTION | storage | NAS_SHARE | quota_free_bytes | PLANNED | NAS_QUOTA_EXHAUSTION | — | — |
| NAS_SNAPSHOT_FAILURE | storage | NAS_VOLUME | snapshot_job_state | PLANNED | — | — | — |
| OBJECT_API_ERRORS | storage | OBJECT_ENDPOINT | http_5xx_rate | PLANNED | OBJECT_STORAGE_ERRORS | — | — |
| OBJECT_AUTH_FAILURE | storage | OBJECT_ENDPOINT | http_403_rate | PLANNED | — | — | — |
| OBJECT_CAPACITY | storage | OBJECT_POOL | usable_bytes | PLANNED | OBJECT_CAPACITY | — | — |
| OBJECT_REDUNDANCY_LOSS | storage | OBJECT_POOL | replica_health | PLANNED | — | — | — |
| OBJECT_REPLICATION_LAG | storage | OBJECT_BUCKET | replication_lag_seconds | PLANNED | — | — | — |
| SAN_CAPACITY | storage | SAN_VOLUME | free_bytes | PLANNED | — | — | — |
| SAN_CONTROLLER_DOWN | storage | SAN_CONTROLLER | health_status | PLANNED | — | — | — |
| SAN_FABRIC_FAULT | storage | SAN_FABRIC | fc_link_errors | PLANNED | — | — | — |
| SAN_LATENCY | storage | SAN_VOLUME | io_latency_ms | PLANNED | — | — | — |
| SAN_MULTIPATH_DEGRADED | storage | SAN_PATH | active_paths | PLANNED | SAN_MULTIPATH_DEGRADED | — | — |
| SAN_REPLICATION_LAG | storage | SAN_VOLUME | replication_lag_seconds | PLANNED | — | — | — |
| CPU_SATURATION | system | HOST | cpu_utilization | PLANNED | — | — | STOP_LAB_CPU_LOAD |
| LINUX_SERVICE_DOWN | system | LINUX_SERVICE | service_health | PLANNED | — | — | — |
| WINDOWS_SERVICE_DOWN | system | WINDOWS_SERVICE | service_health | PLANNED | — | — | — |
| ESXI_CPU_READY | virtualization | ESXI_HOST | cpu_ready_pct | PLANNED | — | — | — |
| ESXI_DATASTORE_FULL | virtualization | DATASTORE | free_bytes | PLANNED | — | — | — |
| ESXI_HOST_DOWN | virtualization | ESXI_HOST | host_health | PLANNED | ESXI_HOST_DOWN | — | — |
| ESXI_MEMORY_CONTENTION | virtualization | ESXI_HOST | balloon_bytes | PLANNED | — | — | — |
| VCENTER_API_DOWN | virtualization | VCENTER | api_health | PLANNED | — | Proxy Enterprise froid historique 47369546120 ; associé à un hôte, pas ESXI_HOST_DOWN | — |
| VCENTER_HA_DEGRADED | virtualization | CLUSTER | ha_health | PLANNED | — | — | — |
| VCENTER_VMOTION_FAILED | virtualization | VCENTER | migration_errors | PLANNED | — | — | — |

## ENTERPRISE_EXPANDED_V2 : 16 variantes modélisées

**Pas de preuve d’observation ni d’autorité d’exécution.** Les alias conservent leurs identifiants ; le lien au catalogue est `RELATED_NOT_EQUIVALENT`.

| Scénario | Type canonique lié | Nœud Twin | Métrique modélisée | Unité | Nominal | Défaut | Candidat (documentation) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| K8S_CAPACITY | K8S_UNSCHEDULABLE | NODE-CI-ENT-K8S-PAR | unschedulable_pods | count | 0 | 8 | REBALANCE_LAB_WORKLOAD |
| POD_CRASH_LOOP | K8S_CRASHLOOP | NODE-CI-ENT-POD-PAY | restart_count_delta | count | 0 | 12 | RESTART_LAB_CONTAINER |
| REGISTRY_PULL_FAILURE | REGISTRY_PULL_FAILURE | NODE-CI-ENT-REGISTRY-PAR | pull_error_rate | percent | 0 | 65 | RESTORE_LAB_IMAGE_REFERENCE |
| DNS_FAILURE | DNS_SERVFAIL | NODE-CI-ENT-DNS-PAR | dns_failure_rate | percent | 0 | 70 | RESET_LAB_DNS_FIXTURE |
| LB_UNHEALTHY | LB_POOL_DEGRADED | NODE-CI-ENT-LB-PAR | healthy_backends | count | 4 | 0 | RESTORE_LAB_BACKEND_POOL |
| FIREWALL_DENIAL | FIREWALL_FLOW_DENIED | NODE-CI-ENT-FW-PAR | blocked_request_rate | percent | 1 | 80 | REVIEW_LAB_RULE_CHANGE |
| TLS_EXPIRY | TLS_EXPIRY | NODE-CI-ENT-TLS-PAY | remaining_validity_days | days | 90 | 0 | RENEW_LAB_CERTIFICATE |
| CACHE_EVICTION | CACHE_EVICTION | NODE-CI-ENT-CACHE-PAY | eviction_rate | count_per_minute | 2 | 900 | RESET_LAB_CACHE_PRESSURE |
| BROKER_BACKLOG | QUEUE_BACKLOG | NODE-CI-ENT-QUEUE-CRM | consumer_lag | messages | 20 | 12000 | RESUME_LAB_CONSUMER |
| BACKUP_FAILURE | BACKUP_FAILURE | NODE-CI-ENT-BACKUP-LYO | failed_backup_jobs | count | 0 | 3 | REVIEW_LAB_BACKUP_RETRY |
| OBJECT_STORAGE_ERRORS | OBJECT_API_ERRORS | NODE-CI-ENT-OBJECT-LYO | request_error_rate | percent | 0 | 55 | RESTORE_LAB_OBJECT_FIXTURE |
| VPN_TUNNEL_LOSS | VPN_TUNNEL_DOWN | NODE-CI-ENT-VPN-LYO | tunnel_availability | percent | 100 | 0 | RECONNECT_LAB_TUNNEL_FIXTURE |
| CACHE_CONNECTION_FAILURE | CACHE_CONNECTION_FAILURE | NODE-CI-ENT-CACHE-PAY | connection_failure_rate | percent | 0 | 75 | RESTORE_LAB_CACHE_CONNECTION |
| BROKER_CONSUMER_FAILURE | BROKER_CONSUMER_FAILURE | NODE-CI-ENT-QUEUE-CRM | active_consumers | count | 4 | 0 | RESUME_LAB_CONSUMER |
| DNS_HIGH_LATENCY | DNS_HIGH_LATENCY | NODE-CI-ENT-DNS-PAR | resolution_latency_ms | ms | 5 | 400 | RESET_LAB_DNS_FIXTURE |
| POD_MEMORY_PRESSURE | POD_MEMORY_PRESSURE | NODE-CI-ENT-POD-PAY | memory_utilization | percent | 35 | 98 | REBALANCE_LAB_WORKLOAD |

## ENTERPRISE_DATACENTER_V3 : 8 variantes modélisées

**Pas de preuve d’observation ni d’autorité d’exécution.** Les alias conservent leurs identifiants ; le lien au catalogue est `RELATED_NOT_EQUIVALENT`.

| Scénario | Type canonique lié | Nœud Twin | Métrique modélisée | Unité | Nominal | Défaut | Candidat (documentation) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ESXI_HOST_DOWN | ESXI_HOST_DOWN | NODE-CI-ENT-ESXI-PAR | host_health | binary | 1 | 0 | — |
| NOVA_COMPUTE_DOWN | NOVA_COMPUTE_DOWN | NODE-CI-ENT-NOVA-LYO | service_health | binary | 1 | 0 | — |
| NEUTRON_NETWORK_FAILURE | NEUTRON_NETWORK_FAILURE | NODE-CI-ENT-NEUTRON-LYO | probe_loss_pct | percent | 0 | 100 | — |
| SAN_MULTIPATH_DEGRADED | SAN_MULTIPATH_DEGRADED | NODE-CI-ENT-SAN-PAR | active_paths | count | 4 | 1 | — |
| NAS_QUOTA_EXHAUSTION | NAS_QUOTA_EXHAUSTION | NODE-CI-ENT-NAS-LYO | quota_free_bytes | bytes | 1073741824 | 0 | — |
| LB_SATURATION | LB_SATURATION | NODE-CI-ENT-LB-PAR | active_connections | count | 120 | 10000 | — |
| FIREWALL_SESSION_FULL | FIREWALL_SESSION_FULL | NODE-CI-ENT-FW-PAR | session_utilization_pct | percent | 25 | 100 | — |
| OBJECT_CAPACITY | OBJECT_CAPACITY | NODE-CI-ENT-OBJPOOL-LYO | usable_bytes | bytes | 10737418240 | 0 | — |

## E10_CAMPAIGN_V1 : 16 variantes modélisées

**Pas de preuve d’observation ni d’autorité d’exécution.** Les alias conservent leurs identifiants ; le lien au catalogue est `RELATED_NOT_EQUIVALENT`.

| Scénario historique | Domaine | Suffixe actif (source E10) | Métrique | Unité | Nominal | Défaut |
| --- | --- | --- | --- | --- | --- | --- |
| WAN_LOSS | network | WAN | packet_loss | percent | 0 | 35 |
| DISK_FULL | storage | STORAGE-PAR | capacity_used | percent | 63 | 98 |
| AUTH_FAILURE | identity | IDENTITY | auth_failure_rate | percent | 1 | 72 |
| DB_LOCK | database | DB-PAY | lock_wait_ms | ms | 5 | 2500 |
| CPU_SATURATION | compute | LINUX-PAR | cpu_utilization | percent | 25 | 97 |
| HR_HTTP_ERRORS | application | ASSET-LYO | http_error_rate | percent | 0.5 | 45 |
| FIN_DEVICE_FAILURE | endpoint | PC-FIN-01 | device_error_count | count | 0 | 12 |
| CRM_TIMEOUT | application | ROOT | request_timeout_rate | percent | 0.2 | 48 |
| MEMORY_PRESSURE | compute | WIN-LYO | memory_utilization | percent | 48 | 96 |
| IO_STALL | storage | STORAGE-LYO | io_wait_ms | ms | 4 | 850 |
| DB_POOL_EXHAUSTION | database | DB-CRM | connection_pool_used | percent | 30 | 100 |
| LOCAL_NETWORK_LOSS | network | NET-LYO | packet_loss | percent | 0 | 65 |
| SALES_DEVICE_FAILURE | endpoint | PC-SALES-01 | device_error_count | count | 0 | 9 |
| PAY_DIRECT_ERROR | application | ROOT | http_error_rate | percent | 0.2 | 29 |
| DB_REPLICA_LAG | database | DB-HR | replication_lag_s | seconds | 1 | 180 |
| HR_DEVICE_FAILURE | endpoint | PC-HR-01 | device_error_count | count | 0 | 15 |
