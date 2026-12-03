"""LAB-only effective Compose configuration check; no daemon or containers."""
import argparse
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile
import yaml
from product_topology_candidate import RUNTIME, audit, document, read, require, sha
from product_topology_compose import qualify, render

PROJECT = 'v3v2audit'
DB = 'synthetic-v2-config-only'
TOKEN = 'synthetic-v2-token-only'


def verify_effective(doc, expected, images, root):
    services = doc['services']
    require(set(services) == RUNTIME, 'effective service inventory')
    require(set(doc['networks']) == {'backend', 'edge'}, 'effective networks')
    require(doc['networks']['backend'].get('internal') is True, 'backend must be internal')
    require(not doc['networks']['edge'].get('internal', False), 'edge network')
    require(set(doc['volumes']) == {'postgres-data', 'temporal-data', 'gamma-audit'}, 'effective volume inventory')
    for name, service in services.items():
        template = expected['services'][name]
        require(service['image'] == images[name]['reference'], 'effective image: '+name)
        require(set(service['networks']) == set(template['networks']), 'effective membership: '+name)
        require(not service.get('privileged', False) and not service.get('build') and not service.get('network_mode'), 'unexpected privilege/build/network mode')
        require(not service.get('devices') and not service.get('cap_add') and not service.get('pid') and not service.get('ipc'), 'unexpected host access')
        require(service.get('environment', {}) == {k:str(v) for k,v in template.get('environment', {}).items()}, 'effective environment: '+name)
        require(service.get('command') == template.get('command'), 'effective command: '+name)
        require(service['healthcheck']['test'] == template['healthcheck']['test'], 'effective healthcheck: '+name)
        actual_deps = service.get('depends_on', {})
        deps = template.get('depends_on', {})
        require(set(actual_deps) == set(deps) and all(actual_deps[k]['condition'] == v['condition'] for k,v in deps.items()), 'effective dependencies: '+name)
        require(service.get('cap_drop', []) == template.get('cap_drop', []), 'effective capabilities: '+name)
        require(service.get('security_opt', []) == template.get('security_opt', []), 'effective security: '+name)
        ports = service.get('ports', [])
        if name == 'gamma':
            require(len(ports) == 1, 'effective GAMMA port count')
            p = ports[0]
            require(p.get('host_ip') == '127.0.0.1' and str(p.get('published')) == '18080' and p.get('target') == 18080 and p.get('protocol', 'tcp') == 'tcp', 'effective GAMMA port')
            require(service.get('user') == '1000:1000' and service.get('read_only') is True and service.get('tmpfs') == ['/tmp:mode=1777'], 'effective GAMMA process boundary')
        else:
            require(not ports, 'unexpected effective port: '+name)
        mounts = []
        for v in service.get('volumes', []):
            require(v['type'] in ('bind','volume'), 'unexpected mount type')
            mounts.append((v['type'],v['source'],v['target'],v.get('read_only',False)))
        wanted = []
        for v in template.get('volumes', []):
            fields = v.split(':')
            src,target = fields[:2]
            bind = src.startswith('./')
            wanted.append(('bind' if bind else 'volume',str((root/src).resolve()) if bind else src,target,len(fields)==3 and fields[2]=='ro'))
        require(sorted(mounts) == sorted(wanted), 'effective mounts: '+name)
    return {'runtime_services': sorted(services), 'hitl_host':'gamma', 'state_volumes':sorted(doc['volumes']), 'loopback_only':True}


def run(producer, signed, cold, support, source):
    static = qualify(producer,signed,cold,support,source)
    images = audit(producer,signed,cold,source)['images']
    raw = render(read(support,'v3-spike/kit/release-lab/compose.template.yml'),images)
    expected = yaml.safe_load(raw.replace('${V3_DB_PASSWORD:?required}',DB).replace('${V3_LAB_TOKEN:?required}',TOKEN))
    with tempfile.TemporaryDirectory(prefix='v3-v2-config-') as tmp:
        root=Path(tmp).resolve()
        (root/'compose.yml').write_text(raw)
        (root/'empty.env').write_text('')
        env={'PATH':os.environ['PATH'],'HOME':os.environ['HOME'],'V3_DB_PASSWORD':DB,'V3_LAB_TOKEN':TOKEN}
        version=subprocess.check_output(['docker','compose','version','--short'],env=env,text=True).strip()
        output=subprocess.check_output(['docker','compose','--project-name',PROJECT,'--project-directory',str(root),'--env-file',str(root/'empty.env'),'-f',str(root/'compose.yml'),'config','--format','json'],env=env,cwd=root)
        effective=document(output)
        result=verify_effective(effective,expected,images,root)
        mutations=(
            lambda d:d['services']['gamma']['ports'][0].update(host_ip='0.0.0.0'),
            lambda d:d['services']['worker'].update(privileged=True),
            lambda d:d['services']['worker']['environment'].update(AIOPS_V3_BOUNDARY='0'),
            lambda d:d['services']['core']['environment'].update(POLICY_URL='http://external.invalid'),
            lambda d:d['services']['gamma'].update(read_only=False),
            lambda d:d['networks']['backend'].update(internal=False),
            lambda d:d['services']['core'].update(image=images['gamma']['reference']),
            lambda d:d['services']['postgres']['volumes'][0].update(source='temporal-data'),
        )
        for mutate in mutations:
            changed=copy.deepcopy(effective)
            mutate(changed)
            try:
                verify_effective(changed,expected,images,root)
            except ValueError:
                continue
            raise ValueError('effective mutation accepted')
    return {'classification':'V3_PRODUCT_V2_EFFECTIVE_COMPOSE_LAB_ONLY','source_sha':source,
            'result':'PASS_CONFIG_ONLY',**result,'compose_version':version,'effective_config_sha256':sha(output),
            'static_rendered_sha256':static['rendered_sha256'],'mutations_rejected':len(mutations),
            'docker_config_executed':True,'runtime_verified':False,'contract_migration_approved':False,
            'product_bom':'NOT_QUALIFIED','production_authorized':False}


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('producer','signed','cold','support'):
        p.add_argument(key,type=Path)
    p.add_argument('--source',required=True)
    a=p.parse_args()
    with ZipFile(a.producer) as producer, ZipFile(a.signed) as signed, ZipFile(a.cold) as cold, ZipFile(a.support) as support:
        print(json.dumps(run(producer,signed,cold,support,a.source),sort_keys=True,indent=2))
