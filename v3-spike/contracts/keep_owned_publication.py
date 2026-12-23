"""Private synthetic publication boundary; no HTTP route or LIVE grant."""
from keep_demo_bridge import project_batch

def publish_keep_lab(deliveries, *, tenant, core_port, token, evidence_port):
    rows = project_batch(deliveries, tenant=tenant)
    # Resolve the existing owned publisher only after batch validation.
    from portal.e17_owned_ingestion import publish_owned
    return publish_owned(rows, tenant=tenant, core_port=core_port,
                         token=token, evidence_port=evidence_port)

def publish_admitted_keep_lab(deliveries, *, store, now, tenant, core_port, token, evidence_port):
    """LAB only: persist delivery identities before any owned publication.

    A failed publication can be retried inside the admission freshness window.
    Admission is atomic; a committed batch can survive publication failure.
    This is not a transactional outbox.
    """
    from event_store import admit_batch
    project_batch(deliveries, tenant=tenant)
    admit_batch(store, [(envelope, instance) for envelope, _, instance in deliveries],
                tenant=tenant, now=now)
    return publish_keep_lab(deliveries, tenant=tenant, core_port=core_port,
                            token=token, evidence_port=evidence_port)
