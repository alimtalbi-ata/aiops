"""Offline image identity comparison, not build attestation or signed admission."""
from oci_transport import read_bom, digest
from oci_update_plan import plan

def lineage(baseline_raw, target_raw, baseline_sha, target_sha):
    delta = plan(baseline_raw, target_raw, baseline_sha, target_sha)
    old, new = read_bom(baseline_raw), read_bom(target_raw)
    rows = {}
    for role, image in sorted(new['images'].items()):
        unchanged = role in delta['unchanged_images']
        rows[role] = dict(manifest_digest=image['manifest_digest'],
                          config_digest=image['config_digest'],
                          identity_status='IDENTICAL_TO_BASELINE' if unchanged else 'CHANGED',
                          baseline_manifest_digest=old['images'][role]['manifest_digest'],
                          build_source_sha=None,
                          build_attested=False)
    return dict(classification='V3_IMAGE_LINEAGE_COMPARISON_ONLY',
                baseline_source_sha=old['source_sha'], target_source_sha=new['source_sha'],
                baseline_bom_sha256=baseline_sha, target_bom_sha256=target_sha,
                images=rows, baseline_signature_verified=False,
                target_signature_verified=False, production_authorized=False)
