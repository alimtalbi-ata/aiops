# Keep / Enterprise convergence

Compared adapter branch with `lab/enterprise-source-convergence-20261220` on 2026-12-23.

| Contract | Identical Git blob on both branches |
|---|---|
| event_store.py | `46eebda32201d8ee91239d7b6d549c34e33acb5e` |
| event.schema.json | `de9be7fb95042162621059f8f2f34a590b88207e` |

No duplicate Event Store or schema is needed. Compatibility is source-level only; it does not certify the packaged OCI or live ingestion. Prometheus and Grafana real formatter lab passed run 51346784614. Zabbix run 51346975659 pending at time of review.

Keep must remain optional, with no Enterprise startup dependency. Do not mount or write Enterprise databases directly. The current store is synthetic-only; locate and qualify the owned ingestion and Evidence interfaces before any operational publication. Preserve trusted tenant and instance scope, stable delivery IDs, and canonical evidence. No automatic provider provisioning or remote actions.
