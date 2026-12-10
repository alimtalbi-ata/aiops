"""Static check of reconstructed LAB Compose against qualified image evidence.
Requires PyYAML; never invokes Docker or qualifies a product release.
"""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile
import yaml
from product_topology_candidate import RUNTIME, require, read, document, sha, audit

class UniqueLoader(yaml.SafeLoader):
    pass

def mapping(loader, node):
    obj = {}
    for key, value in node.value:
        k = loader.construct_object(key)
        require(isinstance(k, str) and k not in obj, 'invalid or duplicate YAML key')
        obj[k] = loader.construct_object(value)
    return obj

UniqueLoader.add_constructor('tag:yaml.org,2002:map', mapping)


def render(template, images):
    text = template.decode('utf-8')
    for name in sorted(RUNTIME):
        marker = '@IMAGE_' + name + '@'
        require(text.count(marker) == 1, 'missing or repeated image marker')
        text = text.replace(marker, images[name]['reference'])
    require('@IMAGE_' not in text, 'unexpected image marker')
    return text


def validate(text, images, *, named_e17_schema=False):
    require(type(named_e17_schema) is bool, "explicit named schema profile required")
    doc = yaml.load(text, Loader=UniqueLoader)
    require(set(doc) == {'services', 'networks', 'volumes'}, 'unexpected compose section')
    services = doc['services']
    require(set(services) == RUNTIME, 'unexpected runtime service')
    require(doc['networks'] == {'edge': {}, 'backend': {'internal': True}}, 'network boundary')
    require(doc['volumes'] == {'postgres-data': {}, 'temporal-data': {}, 'gamma-audit': {}}, 'volume boundary')
    mounts = {
        'postgres': ['postgres-data:/var/lib/postgresql/data',
                     './sql/001_schema.sql:/docker-entrypoint-initdb.d/001_schema.sql:ro',
                     './sql/004_operational_model.sql:/docker-entrypoint-initdb.d/004_operational_model.sql:ro',
                     './sql/008_event_idempotency.sql:/docker-entrypoint-initdb.d/008_event_idempotency.sql:ro',
                     './sql/poc-execution-receipts.sql:/docker-entrypoint-initdb.d/009_poc_execution_receipts.sql:ro'],
        'temporal-postgres': ['temporal-data:/var/lib/postgresql/data'],
        'gamma': ['gamma-audit:/audit'],
    }
    if named_e17_schema:
        mounts['postgres'] += ['./sql/'+name+':/docker-entrypoint-initdb.d/'+name+':ro' for name in
                               ('010_e17_lab_ownership.sql','011_e17_lab_decision_grants.sql',
                                '012_e17_lab_read_grants.sql')]
    allowed = {'image','environment','volumes','healthcheck','networks','depends_on','cap_drop','security_opt','command','user','read_only','tmpfs','ports'}
    for name, service in services.items():
        require(isinstance(service, dict) and set(service) <= allowed, 'unsupported service configuration: '+name)
        require(service['image'] == images[name]['reference'], 'image mismatch: '+name)
        require(service['networks'] == (['backend','edge'] if name == 'gamma' else ['backend']), 'network membership: '+name)
        require(service.get('ports',[]) == (['127.0.0.1:18080:18080'] if name == 'gamma' else []), 'unexpected host port: '+name)
        require(service.get('volumes',[]) == mounts.get(name,[]), 'mount boundary: '+name)
        require(isinstance(service.get('healthcheck'),dict) and bool(service['healthcheck'].get('test')), 'missing healthcheck: '+name)
        require(set(service.get('depends_on',{})) <= RUNTIME - {name}, 'invalid service dependency')
        if name in {'gamma','core','twin','evidence','policy','worker'}:
            require(service.get('cap_drop') == ['ALL'] and service.get('security_opt') == ['no-new-privileges:true'], 'missing process restriction: '+name)
    gamma = services['gamma']
    require(gamma.get('user') == '1000:1000' and gamma.get('read_only') is True and gamma.get('tmpfs') == ['/tmp:mode=1777'], 'gamma process boundary')
    return {'runtime_services': sorted(services), 'loopback_ports': gamma['ports'], 'state_volumes': sorted(doc['volumes']), 'hitl_host': 'gamma'}


def verify_reviewed_template(template):
    # The reviewed checkout is the trust anchor, not the evidence archive.
    reviewed = Path(__file__).with_name('compose.template.yml').read_bytes()
    require(template == reviewed, 'support template differs from reviewed checkout')


def qualify(producer, signed, cold, support, source):
    crosswalk = audit(producer, signed, cold, source)
    template = read(support,'v3-spike/kit/release-lab/compose.template.yml')
    verify_reviewed_template(template)
    pinned = document(read(producer,'e17-bom/compose.pinned.json'))
    expected = {name:{'image': crosswalk['images'][name]['reference']} for name in RUNTIME | {'e17-target'}}
    require(pinned == {'services':expected}, 'qualification pin overlay differs from verified BOM')
    rendered = render(template,crosswalk['images'])
    result = validate(rendered,crosswalk['images'])
    return {'classification':'V3_PRODUCT_V2_STATIC_COMPOSE_CROSSWALK', 'source_sha':source,
            'result':'PASS_STATIC_ONLY', **result, 'template_sha256':sha(template),
            'rendered_sha256':sha(rendered.encode()), 'docker_config_executed':False,
            'runtime_verified':False, 'contract_migration_approved':False,
            'product_bom':'NOT_QUALIFIED','production_authorized':False}

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('producer','signed','cold','support'):
        parser.add_argument(key,type=Path)
    parser.add_argument('--source',required=True)
    a = parser.parse_args()
    with ZipFile(a.producer) as producer, ZipFile(a.signed) as signed, ZipFile(a.cold) as cold, ZipFile(a.support) as support:
        print(json.dumps(qualify(producer,signed,cold,support,a.source),sort_keys=True,indent=2))
