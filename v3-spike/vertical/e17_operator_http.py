"""Explicit loopback LAB E17 commands; no action at page load.

The target owner must attach the scoped service only during its live episode.
This dispatcher is not an authorization boundary and never creates a target.
"""
import json
import re

PREFIX = '/api/v1/e17/operator/'
ROUTES = {PREFIX+'request': {'run_id'},
          PREFIX+'decide': {'run_id','request_id','approved'},
          PREFIX+'submit': {'run_id','receipt_id','receipt_sha256'}}


def _unique(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('duplicate key')
        value[key] = item
    return value


def dispatch(handler, scoped):
    """Handle only the reserved E17 namespace; missing configuration fails closed."""
    path = handler.path
    if not path.startswith(PREFIX):
        return False
    def reply(status, value):
        handler.reply(status, json.dumps(value, separators=(',', ':')).encode())
    denied = {'state':'UNKNOWN','operational_decision':'DENY','production_authorized':False}
    if scoped is None or path not in ROUTES:
        reply(404, denied)
        return True
    try:
        address, port = handler.server.server_address[:2]
        if address != '127.0.0.1' or port in (7770,7777,7790):
            raise ValueError('isolated loopback required')
        host = '127.0.0.1:%d' % port
        if (handler.headers.get_all('Host') != [host] or handler.headers.get_all('Origin') != ['http://'+host]
                or handler.headers.get_all('Content-Type') != ['application/json']
                or handler.headers.get('Transfer-Encoding') is not None):
            raise ValueError('unverified request origin or encoding')
        lengths = handler.headers.get_all('Content-Length', [])
        if len(lengths) != 1 or not re.fullmatch(r'[0-9]{1,4}', lengths[0]):
            raise ValueError('invalid length')
        size = int(lengths[0])
        if not 0 < size <= 4096:
            raise ValueError('invalid length')
        raw = handler.rfile.read(size)
        if len(raw) != size:
            raise ValueError('short body')
        data = json.loads(raw, object_pairs_hook=_unique)
        if type(data) is not dict or set(data) != ROUTES[path]:
            raise ValueError('invalid command schema')
        rid = data['run_id']
        if type(rid) is not str or not re.fullmatch(r'RUN-[A-F0-9]{16}', rid):
            raise ValueError('invalid run')
        if path.endswith('/request'):
            result = scoped.request(rid)
        elif path.endswith('/decide'):
            if (type(data['approved']) is not bool or type(data['request_id']) is not str
                    or not re.fullmatch(r'[A-Za-z0-9_-]{32}', data['request_id'])):
                raise ValueError('invalid approval decision')
            result = scoped.decide(rid, data['request_id'], data['approved'])
        else:
            if not _receipt(data):
                raise ValueError('invalid receipt format')
            result = scoped.submit(rid, {'receipt_id':data['receipt_id'],'receipt_sha256':data['receipt_sha256']})
        if type(result) is not dict or result.get('operational_decision') != 'DENY':
            raise ValueError('invalid service response')
        if 'production_authorized' in result and result['production_authorized'] is not False:
            raise ValueError('invalid service response')
        reply(200, _project(path, rid, result))
    except Exception:
        reply(409, denied)
    return True


def dispatch_read(handler, scoped):
    """GET-only availability: never request approval, call Policy or submit."""
    path = handler.path
    if not path.startswith(PREFIX):
        return False
    def reply(status, value):
        handler.reply(status, json.dumps(value, separators=(',', ':')).encode())
    denied = {'state':'UNKNOWN','operational_decision':'DENY','production_authorized':False}
    match = re.fullmatch(PREFIX + r'availability\?run_id=(RUN-[A-F0-9]{16})', path)
    if scoped is None or match is None:
        reply(404, denied)
        return True
    try:
        address, port = handler.server.server_address[:2]
        host = '127.0.0.1:%d' % port
        if (address != '127.0.0.1' or port in (7770,7777,7790)
                or handler.headers.get_all('Host') != [host]
                or handler.headers.get_all('Origin') not in (None, ['http://'+host])):
            raise ValueError('unverified read origin')
        rid = match.group(1)
        result = scoped.availability(rid)
        if (type(result) is not dict or set(result) != {'run_id','incident_id','state','operational_decision','production_authorized'}
                or result['run_id'] != rid or type(result['incident_id']) is not str
                or not re.fullmatch(r'INC-CI-INGEST-[a-f0-9]{32}', result['incident_id'])
                or result['state'] not in ('AVAILABLE','ALREADY_ATTEMPTED')
                or result['operational_decision'] != 'DENY' or result['production_authorized'] is not False):
            raise ValueError('invalid availability')
        reply(200, result)
    except Exception:
        reply(409, denied)
    return True


def _receipt(data):
    return (type(data.get('receipt_id')) is str and re.fullmatch(r'HITL-[a-f0-9]{32}', data['receipt_id'])
            and type(data.get('receipt_sha256')) is str and re.fullmatch(r'[a-f0-9]{64}', data['receipt_sha256']))


def _project(path, rid, result):
    view = {'run_id':rid,'operational_decision':'DENY','production_authorized':False}
    if path.endswith('/request'):
        key = result.get('request_id')
        if result.get('decision') != 'HUMAN_APPROVAL' or type(key) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{32}', key):
            raise ValueError('invalid request result')
        return {**view,'decision':'HUMAN_APPROVAL','request_id':key}
    if path.endswith('/decide'):
        decision = result.get('decision')
        if decision not in ('DENY','SIMULATE_ONLY') or result.get('executed_on_host') is not False:
            raise ValueError('invalid decision result')
        if decision == 'DENY':
            return {**view,'decision':'DENY'}
        if not _receipt(result):
            raise ValueError('invalid approval receipt')
        return {**view,'decision':decision,'receipt_id':result['receipt_id'],'receipt_sha256':result['receipt_sha256']}
    if (result.get('run_id') != rid or result.get('classification') != 'SYNTHETIC_E17_SUBMISSION_JOURNAL'
            or result.get('state') not in ('UNKNOWN','SUBMITTED')
            or result.get('disposition') not in ('ATTEMPTED','ALREADY_ATTEMPTED')
            or result.get('verification') != 'UNKNOWN' or result.get('automatic_retry') is not False
            or result.get('production_authorized') is not False):
        raise ValueError('invalid submission result')
    return {**view,'state':result['state'],'disposition':result['disposition'],'verification':'UNKNOWN','automatic_retry':False}
