# NovaShop transport convergence (LAB)

Reuse the existing signed distribution rather than rebuilding the eight images.
This adapter is a **preparation step**, not an installer. It authenticates the
original signed statement using an explicitly supplied key digest, verifies the
archive and BOM with the existing strict envelope verifier, and produces a tagged
OCI image layout with unchanged manifest and blob bytes. It never loads the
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
artifact, pins the expected BOM/archive hashes and compares each original raw
manifest and imported rootfs/config after a skopeo round-trip. No application
runtime is started by this workflow. Historical Docker media types are preserved;
transport compatibility is gated by this actual round-trip, not assumed.

Next gates: isolate the nine-service Compose project from Enterprise, generate
Demo-owned secrets, map original Swarm DNS discovery to Compose, test
NovaShop/S3/Redis and persistent-data uninstall behavior; only then incorporate
this transport into the unified Demo installer. No production authorization.
