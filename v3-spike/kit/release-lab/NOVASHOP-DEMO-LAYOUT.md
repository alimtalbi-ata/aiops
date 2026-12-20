# NovaShop transport convergence (LAB)

Reuse the existing signed distribution rather than rebuilding the eight images.
This adapter is a **preparation step**, not an installer. It authenticates the
original signed statement using an explicitly supplied key digest, verifies the
archive and BOM with the existing strict envelope verifier, and produces a tagged
OCI image layout with unchanged config/layer bytes and retained original signed
manifest bytes. Docker v2 media types are converted to native OCI descriptors;
original and derived manifest digests are recorded separately. It never loads the
registry bootstrap, contacts port 15080, initializes Swarm, starts Docker services,
or touches Enterprise.

Historical input:
- GitHub Actions run 49042843966, artifact 16646236728, source
  941d9e70cb5452013614420ff3b0d86e6d48c6e0.
- Producer ID f5c8a4f0-e844-4a68-8e0e-aef6d6f4d520.
- LAB key fingerprint from producer job 150853123864:
  sha256:930e3df2d44c7fd32698a282433cb14934012b00b8d493ac73eca4c361929df5.
  This is a historical CI anchor, not an externally established release authority.

Run from the release-lab source directory:

    python3 novashop_demo_layout.py BUNDLE NEW_ROOT SOURCE_SHA PRODUCER_ID TRUSTED_KEY_SHA

Output: image-bom.json, oci/index.json, oci/oci-layout, shared digest-addressed
blobs, receipt.json. All eight role names appear as OCI reference annotations;
candidate Docker tags are content-derived under aiops-demo-lab/nova-*.
The source archive is preserved. No existing destination is overwritten.

The dedicated GitHub Actions workflow first runs a synthetic signed fixture with
negative key, tamper and destination controls; then downloads the historical
artifact, pins the expected BOM/archive hashes and compares original and derived manifest digests, config/layer descriptor identities,
and imported rootfs/config after a skopeo round-trip. The workflow now also starts the isolated application runtime after transport verification. Historical Docker manifest files remain available as proof; only derived manifests
are addressed by the native index. Run 50662881533 verified 82 blobs but Skopeo 1.13
rejected Docker v2 MIME in an OCI index; this normalization addresses that failure.
Transport compatibility is gated by the new round-trip, not assumed.

Next gates: incorporate the qualified standalone transport and Compose renderer into the unified Demo installer, then qualify coexistence and removal against Enterprise. No production authorization.

## Compose candidate

The separate renderer `novashop_demo_compose.py` authenticates the same
historical bundle and copies only the six named signed runtime configurations;
the Prometheus Swarm DNS entries are adapted to Compose service DNS. It renders
nine services, eight content-derived tags, an internal Demo bridge and two
Demo-scoped volumes, no published ports by default, four per-render random
credentials in a mode-0600 env file. An optional loopback-only gateway uses
18082. No Swarm, Docker socket, host networking, privileged container, build,
upstream pull or Enterprise dependency is configured. Internal Redis is not
authenticated separately; keep this private LAB network isolated.
Fault endpoints default to disabled. The CI smoke tests catalog, Redis, S3 media
and PostgreSQL/S3 persistence across targeted down/up. It does not yet test
fault campaigns on this Compose variant or Enterprise interoperability.
Use the renderer only in a fresh destination; do not regenerate secrets over
persisted volumes. No automatic installation or volume deletion is provided.

## Recorded standalone qualification

- Run 50670276487: PASS; evidence artifact 17383403536.
- Run 50670372231: PASS; evidence artifact 17384415405; all 11 job steps succeeded, including offline startup and persistence.
- Gateway waits for healthy API replicas; S3 latency proxy uses HTTP readiness on port 8333.
- These receipts do not qualify a unified installer, Enterprise interoperability, fault campaigns or production.
