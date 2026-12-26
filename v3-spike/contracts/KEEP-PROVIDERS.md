# Keep provider reuse inventory

Source: alimtalbi-ata/keep commit 3e975917cfee5a47e86a16aa8bde4c2a01c21c22.

| Provider | Verified source | Integration boundary |
| --- | --- | --- |
| Prometheus | keep/providers/prometheus_provider/prometheus_provider.py | Alertmanager webhook, resolved notifications, fingerprint, severity mapping; reuse normalized output |
| Grafana | keep/providers/grafana_provider/grafana_provider.py | Alert webhook, pull and topology; separate read-only topology from alert admission |
| Zabbix | keep/providers/zabbix_provider/zabbix_provider.py | Push/pull, event ID; do not grant action.create, mediatype.create or event.acknowledge for passive ingestion |

All three import Keep runtime context and base providers. Do not copy entire providers into Enterprise. Prefer an optional isolated Keep runtime bridge with a versioned normalized alert contract; this is a proposed architecture, not a deployed service. Existing native Enterprise integrations take precedence. No automatic webhook provisioning or source mutation. TLS verification required. Credentials never enter evidence.

Next gate: inspect existing Enterprise collector and Evidence APIs, then use sanitized provider fixtures and verify normalized output against the existing synthetic adapter. Distinguish source fingerprint from stable delivery ID. No LIVE authorization.
