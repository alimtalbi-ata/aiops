"""Five-role source impact preview; never authorizes reuse or skips builds."""
from oci_transport import require
ROLES = frozenset(('core','twin','evidence','policy','worker'))

def impact(paths):
    require(isinstance(paths, (list, tuple)) and all(isinstance(p,str) and p
            and not p.startswith('/') and '..' not in p.split('/') for p in paths),
            'repository-relative changed paths required')
    affected, unresolved = set(), set()
    for path in paths:
        if path in ('app/requirements.txt','app/.dockerignore') or path.startswith('app/shared/'):
            affected.update(ROLES)
        elif any(path.startswith('app/'+role+'/') for role in ROLES):
            affected.update(role for role in ROLES if path.startswith('app/'+role+'/'))
        else:
            unresolved.add(path)
    return dict(classification='V3_CORE_BUILD_IMPACT_PREVIEW',
                directly_impacted=sorted(affected), unresolved_paths=sorted(unresolved),
                reuse_authorized=False, complete_enterprise_plan=False,
                base_image_identity_verified=False, production_authorized=False)
