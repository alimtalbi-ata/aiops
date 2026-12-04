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


def require_known_keys(value, allowed, label):
    require(type(value) is dict, 'invalid effective '+label)
    unknown=set(value)-set(allowed)
    require(not unknown, 'unexpected effective '+label+' keys: '+','.join(sorted(unknown)))


def verify_effective(doc, expected, images, root):
    require(set(doc) <= {'name','services','networks','volumes'}, 'unexpected effective section')
    require(doc.get('name') == PROJECT, 'effective project identity')
    services = doc['services']
    require(set(services) == RUNTIME, 'effective service inventory')
    require(set(doc['networks']) == {'backend', 'edge'}, 'effective networks')
    require(doc['networks']['backend'].get('internal') is True, 'backend must be internal')
    require(not doc['networks']['edge'].get('internal', False), 'edge network')
    require(set(doc['volumes']) == {'postgres-data', 'temporal-data', 'gamma-audit'}, 'effective volume inventory')
    # Normalization must not redirect state into another project or host storage.
    for name, network in doc['networks'].items():
        require_known_keys(network, {'name','internal','driver','ipam','external',
            'attachable','enable_ipv4','enable_ipv6','driver_opts','labels'}, 'network '+name)
        require(network.get('name') == PROJECT+'_'+name and network.get('driver','bridge') == 'bridge',
                'effective network identity: '+name)
        require(network.get('external',False) is False and network.get('attachable',False) is False
                and network.get('enable_ipv4',True) is True and network.get('enable_ipv6',False) is False,
                'non-default effective network flags: '+name)
        require(network.get('driver_opts') in (None,{}) and network.get('labels') in (None,{}),
                'non-default effective network options: '+name)
        ipam=network.get('ipam') or {}
        require_known_keys(ipam, {'driver','config','options'}, 'IPAM '+name)
        require(ipam.get('driver') in (None,'','default') and ipam.get('config') in (None,[])
                and ipam.get('options') in (None,{}), 'non-default effective IPAM: '+name)
    for name, volume in doc['volumes'].items():
        require_known_keys(volume, {'name','driver','external','driver_opts','labels'}, 'volume '+name)
        require(volume.get('name') == PROJECT+'_'+name and volume.get('driver','local') == 'local',
                'effective volume identity: '+name)
        require(volume.get('external',False) is False and volume.get('driver_opts') in (None,{})
                and volume.get('labels') in (None,{}), 'non-default effective volume options: '+name)
    for name, service in services.items():
        template = expected['services'][name]
        # Compose may normalize known fields, but must not introduce executable
        # overrides, foreign namespace links, secrets or host resource grants.
        allowed = set(template) | {'command','entrypoint'}
        require_known_keys(service, allowed, 'service '+name)
        require(service.get('entrypoint') is None, 'effective entrypoint override: '+name)
        for network, options in service['networks'].items():
            require(options is None or options == {}, 'unexpected network attachment: '+name)
        require(service['image'] == images[name]['reference'], 'effective image: '+name)
        require(set(service['networks']) == set(template['networks']), 'effective membership: '+name)
        require(not service.get('privileged', False) and not service.get('build') and not service.get('network_mode'), 'unexpected privilege/build/network mode')
        require(not service.get('devices') and not service.get('cap_add') and not service.get('pid') and not service.get('ipc'), 'unexpected host access')
        require(service.get('environment', {}) == {k:str(v) for k,v in template.get('environment', {}).items()}, 'effective environment: '+name)
        require(service.get('command') == template.get('command'), 'effective command: '+name)
        health=service['healthcheck']
        wanted_health=template['healthcheck']
        require_known_keys(health, set(wanted_health)|{'disable','start_period','start_interval'}, 'healthcheck '+name)
        require(all(health.get(k)==v for k,v in wanted_health.items()), 'effective healthcheck: '+name)
        require(health.get('disable',False) is False, 'disabled healthcheck: '+name)
        for k in ('start_period','start_interval'):
            if k not in wanted_health:
                require(health.get(k) in (None,'0s',0), 'unexpected healthcheck duration: '+name)
        actual_deps = service.get('depends_on', {})
        deps = template.get('depends_on', {})
        require(set(actual_deps) == set(deps) and all(
            actual_deps[k]['condition'] == v['condition']
            and actual_deps[k].get('required',True) is True
            and actual_deps[k].get('restart',False) is False
            and set(actual_deps[k]) <= {'condition','required','restart'}
            for k,v in deps.items()), 'effective dependencies: '+name)
        require(service.get('cap_drop', []) == template.get('cap_drop', []), 'effective capabilities: '+name)
        require(service.get('security_opt', []) == template.get('security_opt', []), 'effective security: '+name)
        ports = service.get('ports', [])
        if name == 'gamma':
            require(len(ports) == 1, 'effective GAMMA port count')
            p = ports[0]
            require_known_keys(p, {'host_ip','published','target','protocol','mode'}, 'GAMMA port')
            require(p.get('mode','ingress') == 'ingress', 'effective GAMMA port mode')
            require(p.get('host_ip') == '127.0.0.1' and str(p.get('published')) == '18080' and p.get('target') == 18080 and p.get('protocol', 'tcp') == 'tcp', 'effective GAMMA port')
            require(service.get('user') == '1000:1000' and service.get('read_only') is True and service.get('tmpfs') == ['/tmp:mode=1777'], 'effective GAMMA process boundary')
        else:
            require(not ports, 'unexpected effective port: '+name)
        mounts = []
        for v in service.get('volumes', []):
            require(v['type'] in ('bind','volume'), 'unexpected mount type')
            require_known_keys(v, {'type','source','target','read_only',v['type']}, 'mount '+name)
            options=v.get(v['type'])
            if options is None:
                options={}
            if v['type']=='bind':
                require_known_keys(options, {'create_host_path','propagation'}, 'bind '+name)
                require(options.get('create_host_path',True) is True
                        and options.get('propagation','rprivate') in ('','rprivate'),
                        'unexpected bind options: '+name)
            else:
                require_known_keys(options, {'nocopy','subpath'}, 'volume mount '+name)
                require(options.get('nocopy',False) is False and options.get('subpath') in (None,''),
                        'unexpected volume mount options: '+name)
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
        # Explicit neutral defaults must be accepted without authorizing any
        # custom IPAM, external resource, driver option or network flag.
        normalized=copy.deepcopy(effective)
        for network in normalized['networks'].values():
            network.update(external=False,attachable=False,enable_ipv4=True,enable_ipv6=False,
                           ipam={'driver':'default','config':[],'options':{}},driver_opts={},labels={})
        for volume in normalized['volumes'].values():
            volume.update(external=False,driver_opts={},labels={})
        for name, service in normalized['services'].items():
            service['entrypoint']=None
            if 'command' not in expected['services'][name]:
                service['command']=None
        verify_effective(normalized,expected,images,root)
        mutations=(
            lambda d:d['services']['gamma']['ports'][0].update(host_ip='0.0.0.0'),
            lambda d:d['services']['worker'].update(privileged=True),
            lambda d:d['services']['worker']['environment'].update(AIOPS_V3_BOUNDARY='0'),
            lambda d:d['services']['core']['environment'].update(POLICY_URL='http://external.invalid'),
            lambda d:d['services']['gamma'].update(read_only=False),
            lambda d:d['networks']['backend'].update(internal=False),
            lambda d:d['services']['core'].update(image=images['gamma']['reference']),
            lambda d:d['services']['postgres']['volumes'][0].update(source='temporal-data'),
            lambda d:d.update(name='foreignproject'),
            lambda d:d['volumes']['gamma-audit'].update(external=True),
            lambda d:d['volumes']['postgres-data'].update(name='foreign_postgres'),
            lambda d:d['volumes']['temporal-data'].update(driver_opts={'type':'none','o':'bind','device':'/tmp'}),
            lambda d:d['networks']['backend'].update(external=True),
            lambda d:d['networks']['edge'].update(name='foreign_edge'),
            lambda d:d['networks']['edge'].update(driver='host'),
            lambda d:d['networks']['backend'].update(ipam={'config':[{'subnet':'192.0.2.0/24'}]}),
            lambda d:d['networks']['backend'].update(ipam={'driver':'foreign'}),
            lambda d:d['networks']['backend'].update(enable_ipv6=True),
            lambda d:d['networks']['edge'].update(attachable=True),
            lambda d:d['networks']['backend'].update(driver_opts={'com.docker.network.bridge.name':'foreign'}),
            lambda d:d['volumes']['gamma-audit'].update(driver='foreign'),
            lambda d:d['services']['worker'].update(entrypoint=['/bin/true']),
            lambda d:d['services']['core'].update(extra_hosts=['policy:192.0.2.1']),
            lambda d:d['services']['gamma'].update(userns_mode='host'),
            lambda d:d['services']['core']['networks'].update(backend={'aliases':['policy']}),
            lambda d:d['services']['core']['depends_on']['postgres'].update(required=False),
            lambda d:d['services']['core'].update(command=[]),
            lambda d:d['services']['core'].update(entrypoint=[]),
            lambda d:d['services']['core']['healthcheck'].update(disable=True),
            lambda d:d['services']['core']['healthcheck'].update(interval='1h'),
            lambda d:d['services']['worker']['healthcheck'].update(retries=1),
            lambda d:d['services']['gamma']['ports'][0].update(mode='host'),
            lambda d:d['services']['gamma']['ports'][0].update(app_protocol='http'),
            lambda d:d['services']['gamma']['volumes'][0].update(volume={'subpath':'foreign'}),
            lambda d:d['services']['gamma']['volumes'][0].update(volume={'nocopy':True}),
            lambda d:next(v for v in d['services']['postgres']['volumes'] if v['type']=='bind').update(bind={'propagation':'rshared'}),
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
            'neutral_normalization_defaults_verified':True,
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
