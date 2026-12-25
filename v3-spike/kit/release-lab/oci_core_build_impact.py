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

def enterprise_preview(paths):
    core = impact(paths)
    affected = set(core['directly_impacted'])
    for p in paths:
        if p.startswith('v3-spike/vertical/') or p in (
            'v3-spike/kit/gamma-container.py','v3-spike/kit/gamma-enterprise.Dockerfile',
            'app/policy/lab_admission_journal.py','app/policy/lab_autonomy.py',
            'app/worker/v3_autonomous_contract.py','.dockerignore'):
            affected.add('gamma')
        if p.startswith(('v3-spike/vertical/','v3-spike/qa/','app/policy/')):
            affected.update(('e17-target','capacity-client','enterprise-owner','enterprise-browser'))
        if p.startswith(('app/worker/','app/shared/')) or p == 'app/requirements.txt':
            affected.update(('e17-target','capacity-client','enterprise-owner','enterprise-browser'))
        if p in ('app/core/main.py','app/core/v3_e32_reconcile.py','app/core/v3_e32_select.py',
                 'app/core/v3_e32_run_source.py','app/core/v3_e32_native_reconcile.py'):
            affected.add('enterprise-owner')
        if p.startswith('v3-spike/kit/') or p.startswith('.github/workflows/'):
            affected.update(('gamma','e17-target','capacity-client','enterprise-owner','enterprise-browser'))
        if p in ('integration/n8n/v3/gateway.py','v3-spike/kit/n8n/gateway.Dockerfile'):
            affected.add('n8n-intake')
        if p in ('v3-spike/kit/mattermost-native-callback.py','v3-spike/kit/mattermost-callback.Dockerfile') or p.startswith('v3-spike/vertical/'):
            affected.add('mattermost-callback')
        if p.startswith('v3-spike/kit/') or p.startswith('.github/workflows/') or p == '.dockerignore':
            affected.update(('n8n-intake','mattermost-callback'))
    return {**core, 'classification':'V3_PARTIAL_ENTERPRISE_BUILD_IMPACT_PREVIEW',
            'directly_impacted':sorted(affected),
            'source_sha_bound_roles':['capacity-client','enterprise-browser','enterprise-owner','n8n-intake','mattermost-callback'],
            'external_image_roles':sorted(__import__('oci_transport').FULL_ENTERPRISE_SERVICES - ROLES - {'gamma','e17-target','capacity-client','enterprise-owner','enterprise-browser','n8n-intake','mattermost-callback'}),
            'reuse_authorized':False}
