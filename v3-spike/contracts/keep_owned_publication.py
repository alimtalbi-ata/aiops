"""Private synthetic publication boundary; no HTTP route or LIVE grant."""
from keep_demo_bridge import project_batch

def publish_keep_lab(deliveries, *, tenant, core_port, token, evidence_port):
    rows = project_batch(deliveries, tenant=tenant)
    # Resolve the existing owned publisher only after batch validation.
    from portal.e17_owned_ingestion import publish_owned
    return publish_owned(rows, tenant=tenant, core_port=core_port,
                         token=token, evidence_port=evidence_port)
