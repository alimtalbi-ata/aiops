"""Bounded read-only GAMMA navigation across recovered and refused Runs."""
import hashlib
import json
import re

FAMILIES = ('CPU_SATURATION', 'DISK_CAPACITY', 'DB_CONNECTION_SATURATION')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def navigation_plan(report):
    good = {c['incident_type']: c for c in report['cases']}
    denied = {c['incident_type']: c for c in report['negative_cases']}
    require(len(good) == len(report['cases']) == len(denied) == len(report['negative_cases']) == 3
            and set(good) == set(denied) == set(FAMILIES), 'navigation family inventory')
    route = []
    for kind in FAMILIES:
        for case, positive in ((good[kind], True), (denied[kind], False)):
            rid = case['original_run_id']
            require(re.fullmatch(r'RUN-[A-F0-9]{16}', rid) and case['status'] == ('RECOVERED' if positive else 'ESCALATED'), 'navigation identity')
            rows = []
            case_id = None
            if positive:
                learned = case['learn']['record']
                case_id = learned['case_id']
                require(learned['source_run_id'] == rid and digest(learned) == case['learn']['case_sha256'], 'navigation Learn binding')
                rows = [{'case': learned, 'case_sha256': case['learn']['case_sha256']}]
            catalog = {'classification': 'SYNTHETIC_MEASURED_RESOLUTION_CATALOG', 'run_id': rid,
                'state': 'REFERENCES_ONLY' if positive else 'NO_LOCAL_REFERENCE', 'cases': rows,
                'limit': 20, 'observed_evidence': False, 'production_authorized': False, 'operational_decision': 'DENY'}
            route.append({'run_id': rid, 'incident_type': kind, 'learned_reference_present': positive,
                'case_id': case_id, 'catalog_sha256': digest(catalog)})
    require(len({row['run_id'] for row in route}) == 6, 'duplicate navigation Run')
    return route + [dict(route[0])]


def validate_navigation(report, browser, *, strict=False):
    require(browser['source_sha'] == report['source_sha'] and browser['inference_performed'] is False
            and browser['production_authorized'] is False, 'navigation source or authority')
    if 'navigation_views' not in browser:
        require(not strict, 'navigation receipt required')
        return {'strict_pass': False, 'transitions': 0}
    # Canonical JSON comparison distinguishes booleans from numeric 0/1.
    require(digest(browser['navigation_views']) == digest(navigation_plan(report)),
            'navigation order, type or catalog mismatch')
    return {'strict_pass': True, 'transitions': 7}
