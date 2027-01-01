"""Differential inventory only; not a signature or activation authorization."""
from oci_transport import verify, require, read_bom

def inventory(baseline, target, baseline_sha, target_sha):
    old = verify(baseline, baseline_sha)
    new = verify(target, target_sha)
    require(read_bom((baseline / "image-bom.json").read_bytes())["classification"] ==
            read_bom((target / "image-bom.json").read_bytes())["classification"],
            "profile change forbidden")
    before = {p.name for p in (baseline / "blobs").iterdir()}
    after = {p.name for p in (target / "blobs").iterdir()}
    added = sorted(after - before)
    reused = sorted(after & before)
    return dict(classification="V3_OCI_DELTA_INVENTORY",
                baseline_bom_sha256=baseline_sha, target_bom_sha256=target_sha,
                added_blobs=["sha256:" + d for d in added],
                reused_blobs=["sha256:" + d for d in reused],
                removed_blobs=["sha256:" + d for d in sorted(before-after)],
                added_bytes=sum((target / "blobs" / d).stat().st_size for d in added),
                target_bytes=new["bytes"], baseline_bytes=old["bytes"],
                signature_verified=False, production_authorized=False)
