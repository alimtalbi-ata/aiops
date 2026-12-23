# Keep OSS adapter (synthetic only)

Refs #1153 and #1155. Upstream reference: keephq/keep at 3e975917cfee5a47e86a16aa8bde4c2a01c21c22. No copied Keep code or EE dependency.

## Contract
Trusted caller supplies tenant, instance, CI, domain, stable delivery ID and UTC time. Never derive tenant from alert labels. Delivery identity is not incident grouping identity. Retries must reuse the original delivery ID and timestamp. The existing Event Store enforces scope, freshness and identity conflicts.

normalize_with_evidence returns an envelope and canonical JSON bytes. verify_evidence checks the digest only; it is not authentication. Canonical bytes are not original wire bytes. No durable evidence publication is implemented. Do not send secrets or real customer payloads to this synthetic adapter.

## Qualification
CI run 51342673666 passed at ab4a39a4eded4e50d1c564eb431281bdcb5e8ba8.
Run locally from v3-spike/contracts:
    python -m unittest -v test_keep_adapter test_keep_admission
    python event_store.py -v

## Remaining gates
Identify the canonical Enterprise Evidence write API and authenticated ownership contract; retain original wire bytes separately where permitted, define retention and redaction, and test atomic publication/recovery. No parallel evidence database. Verify exact OCI source baseline before integration. No LIVE, new route, runtime dependency or OCI change is authorized by this prototype.

## Lifecycle persistence acceptance criteria
The current atomic queue stores envelope digests, not canonical alert bytes. Do not reconstruct source status from the digest alone. A versioned LAB migration must preserve existing events and pending publications, atomically bind verified canonical evidence to tenant/instance/event, and reject conflicting evidence. Historical rows without evidence remain UNKNOWN. Readback must verify the digest before lifecycle projection. Test restart, rollback, replay, cross-tenant access, out-of-order events and bounded history. No automatic incident closure or LIVE admission.
