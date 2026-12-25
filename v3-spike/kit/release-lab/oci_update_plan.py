"""Read-only image delta; not a service restart or build dependency plan."""
from oci_transport import read_bom, digest, require, FULL_ENTERPRISE_PROFILE, FULL_ENTERPRISE_SERVICES

def plan(baseline_raw, target_raw, baseline_sha, target_sha):
    require(digest(baseline_raw) == baseline_sha and digest(target_raw) == target_sha,
            'BOM identity mismatch')
    old, new = read_bom(baseline_raw), read_bom(target_raw)
    require(old['classification'] == new['classification'] == FULL_ENTERPRISE_PROFILE
            and set(old['images']) == set(new['images']) == FULL_ENTERPRISE_SERVICES,
            'exact Enterprise inventory required')
    changed = sorted(k for k in FULL_ENTERPRISE_SERVICES if old['images'][k] != new['images'][k])
    return dict(classification='V3_ENTERPRISE_IMAGE_DELTA_ONLY',
                baseline_bom_sha256=baseline_sha, target_bom_sha256=target_sha,
                changed_images=changed, unchanged_images=sorted(FULL_ENTERPRISE_SERVICES-set(changed)),
                service_restart_plan_qualified=False, support_delta_qualified=False,
                schema_compatibility_qualified=False, production_authorized=False)
