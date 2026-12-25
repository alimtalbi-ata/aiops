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
                baseline_source_sha=old['source_sha'], target_source_sha=new['source_sha'],
                changed_image_count=len(changed), unchanged_image_count=len(FULL_ENTERPRISE_SERVICES)-len(changed),
                image_changes_required=bool(changed),
                service_restart_plan_qualified=False, support_delta_qualified=False,
                schema_compatibility_qualified=False, production_authorized=False)


def activation_preview(baseline_raw, target_raw, baseline_sha, target_sha, running):
    """Compare observed role-to-reference inventory; never execute Compose."""
    result = plan(baseline_raw, target_raw, baseline_sha, target_sha)
    old, new = read_bom(baseline_raw), read_bom(target_raw)
    require(isinstance(running, dict) and set(running) <= FULL_ENTERPRISE_SERVICES,
            'unknown running role')
    drift = sorted(role for role, ref in running.items()
                   if ref != old['images'][role]['reference'])
    changed = set(result['changed_images'])
    return {**result, 'classification': 'V3_ENTERPRISE_ACTIVATION_PREVIEW_ONLY',
            'baseline_drift': drift,
            'running_changed_roles': sorted(changed & set(running)),
            'inactive_changed_roles': sorted(changed - set(running)),
            'running_unchanged_roles': sorted(set(running) - changed),
            'candidate_image_replacements': {
                role: {'before': old['images'][role]['reference'],
                       'after': new['images'][role]['reference']}
                for role in sorted(changed & set(running))
                if role not in drift and old['images'][role]['reference'] != new['images'][role]['reference']},
            'observed_inventory_matches_baseline': not drift,
            'activation_performed': False}
