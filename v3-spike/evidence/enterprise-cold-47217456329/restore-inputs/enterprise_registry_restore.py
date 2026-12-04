#!/usr/bin/env python3
"""Bounded LAB registry restoration. No product containers or production authorization."""
import argparse
from contextlib import contextmanager
import http.client
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path
from enterprise_restore_inputs import SOURCE, TRUST, ROLES, pref, require, verified_inputs
from enterprise_daemon_guard import guarded_session
from enterprise_cold_pull import cold_pull
from enterprise_base_start import qualify_base
from enterprise_capacity_start import qualify_capacity, CapacityFailure

PORT = 15080
SCOPE = 'ENTERPRISE_RESTORE_DISPOSABLE_LAB_ONLY'


def verify_registry(row, cid, name, image_id, session, require_running=True):
    require(row['Id'] == cid and row['Name'] == '/' + name and row['Image'] == image_id, 'registry identity mismatch')
    cfg, host = row['Config'], row['HostConfig']
    require(cfg['Image'] == TRUST['registry'] and cfg['Labels']['io.aiops.scope'] == SCOPE
            and cfg['Labels']['io.aiops.restore-session'] == session, 'registry ownership mismatch')
    require(host['Privileged'] is False and not host.get('Binds') and not host.get('Devices')
            and host['NetworkMode'] == 'bridge', 'unsafe registry configuration')
    require(host['PortBindings'] == {'5000/tcp':[{'HostIp':'127.0.0.1','HostPort':str(PORT)}]}, 'registry exposure mismatch')
    require(all(x['Type']=='volume' and x['Destination']=='/var/lib/registry' for x in row['Mounts'])
            and len(row['Mounts'])==1, 'registry storage mismatch')
    require(type(row['State']['Running']) is bool, 'registry state invalid')
    if require_running:
        require(row['State']['Running'] is True, 'registry not running')


def checked_mutation(recheck, operation):
    recheck()
    result = operation()
    recheck()
    return result


def error_categories(stderr):
    if isinstance(stderr, bytes):
        stderr = stderr[:65536].decode('utf-8', errors='replace')
    text = (stderr or '')[:65536].lower()
    patterns = {
        'PORT_BIND': ('address already in use', 'port is already allocated', 'failed to bind', 'bind: permission denied'),
        'CGROUP': ('cgroup', 'systemd scope', 'delegation'),
        'OCI_RUNTIME': ('oci runtime', 'shim task', 'runc'),
        'ROOTLESS_NETWORK': ('rootlesskit', 'slirp4netns', 'iptables', 'network namespace', 'failed to program'),
        'PERMISSION': ('permission denied', 'operation not permitted'),
        'NETWORK_NOT_FOUND': ('network not found', 'network bridge not found'),
        'STORAGE': ('no space left', 'failed to mount', 'overlayfs'),
        'IMAGE_NOT_FOUND': ('no such image', 'image not found'),
    }
    return [label for label, needles in patterns.items() if any(n in text for n in needles)] or ['UNCLASSIFIED']


class DockerFailure(RuntimeError):
    def __init__(self, phase, code, stderr):
        super().__init__('docker operation failed')
        self.phase, self.code, self.categories = phase, code, error_categories(stderr)


@contextmanager
def temporary_registry(docker, recheck, name, image_id, session):
    cid = None
    def owned(require_running=True):
        recheck()
        verify_registry(json.loads(docker('container','inspect',cid))[0],cid,name,image_id,session,require_running)
        recheck()
    try:
        recheck()
        cid = docker('container','create','--pull','never','--name',name,'--network','bridge',
                     '--label','io.aiops.scope='+SCOPE,'--label','io.aiops.restore-session='+session,
                     '-p','127.0.0.1:'+str(PORT)+':5000/tcp',TRUST['registry'])
        require(re.fullmatch(r'[a-f0-9]{64}',cid),'invalid registry container id')
        owned(False)
        checked_mutation(recheck,lambda:docker('container','start',cid))
        owned()
        yield cid, owned
    finally:
        if cid is not None and re.fullmatch(r'[a-f0-9]{64}',cid):
            # Cleanup must accept a stopped, exactly owned container after start failure.
            # Never remove by name or on an identity/ownership failure.
            owned(False)
            checked_mutation(recheck,lambda:docker('container','rm','-f','-v',cid))


def restore(root, support, proof, payload, pull_images=False, start_base=False, functional=False, capacity=False, retain_demo=False):
    require(os.getuid()!=0,'ROOT_USER_REFUSED')
    require(not start_base or pull_images,'base startup requires local images')
    require(not functional or start_base,'functional smoke requires base startup')
    require(not capacity or functional,'capacity campaign requires functional smoke')
    require(not retain_demo or capacity,'retained demo requires capacity campaign')
    with verified_inputs(support,proof,payload) as (inputs, verified):
        require(verified['payload_verified'] is True and verified['content_receipt']['blobs']==92
                and verified['content_receipt']['images']==13, 'full payload required')
        with guarded_session(root) as (observed, recheck):
            require(observed['daemon_id']!=TRUST['producer'],'producer daemon refused')
            cli = next((p for p in (Path('/usr/bin/docker'),Path('/usr/local/bin/docker')) if p.is_file()),None)
            require(cli is not None,'Docker CLI missing')
            env={'PATH':'/usr/bin:/bin:/usr/local/bin','HOME':str(root),'LANG':'C','LC_ALL':'C'}
            def docker(*args,input_text=None):
                phase = '_'.join(args[:2]) if args[0] in ('container','image','volume') else args[0]
                try:
                    return subprocess.check_output([str(cli),'--config',str(root/'docker-client'),
                        '--host','unix://'+str(root/'docker.sock'),*args],env=env,cwd=root,
                        **({'stdin':subprocess.DEVNULL} if input_text is None else {'input':input_text}),stderr=subprocess.PIPE,timeout=600,text=True).strip()
                except subprocess.CalledProcessError as exc:
                    raise DockerFailure(phase,exc.returncode,exc.stderr) from None
            def mutate(*args):
                return checked_mutation(recheck,lambda:docker(*args))
            # Refuse a pre-existing endpoint, even if it is not attached to this daemon.
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
                probe.bind(('127.0.0.1',PORT))
            mutate('pull','--platform','linux/amd64',TRUST['registry'])
            image=json.loads(docker('image','inspect',TRUST['registry']))[0]
            digest=TRUST['registry'].split('@')[1]
            require(image['Os']=='linux' and image['Architecture']=='amd64' and
                    any(x in (TRUST['registry'],'registry@'+digest,'docker.io/library/registry@'+digest) for x in image['RepoDigests']), 'registry image mismatch')
            require(re.fullmatch(r'sha256:[a-f0-9]{64}',image['Id']),'registry image id invalid')
            session=secrets.token_hex(16)
            name='v3-enterprise-restore-'+session
            with temporary_registry(docker,recheck,name,image['Id'],session) as (cid, owned):
                for _ in range(40):
                    try:
                        conn=http.client.HTTPConnection('127.0.0.1',PORT,timeout=2)
                        try:
                            conn.request('GET','/v2/'); response=conn.getresponse(); ready=response.status==200
                        finally: conn.close()
                        if ready: break
                    except OSError: pass
                    time.sleep(1)
                else: raise ValueError('registry not ready')
                owned()
                release=inputs/'support/v3-spike/kit/release-lab'
                # The verified original importer checks every blob and manifest readback.
                code='import json,sys; from pathlib import Path; from oci_import import restore; print(json.dumps(restore(Path(sys.argv[1]),sys.argv[2],port=15080),sort_keys=True))'
                restored=json.loads(subprocess.check_output([sys.executable,'-E','-s','-B','-c',code,
                    str(inputs/'content'),pref('bom')],cwd=release,env=env,stderr=subprocess.PIPE,timeout=1200))
                owned()
                bom=json.loads((inputs/'content/image-bom.json').read_bytes())
                require(restored['result']=='PASS' and restored['source_sha']==SOURCE and restored['production_authorized'] is False
                        and restored['blobs']==92 and set(restored['manifests'])==ROLES and restored['manifests']==
                        {name:row['manifest_digest'] for name,row in bom['images'].items()},'restore receipt mismatch')
                result={'classification':'ENTERPRISE_GUARDED_REGISTRY_RESTORE_ONLY','source_sha':SOURCE,
                        'daemon_id':observed['daemon_id'],'result':'PASS_REGISTRY_RESTORE',
                        'manifests':restored['manifests'],'blobs':restored['blobs'],'bytes':restored['bytes'],
                        'bom_sha256':pref('bom'),'registry_container_id':cid,'registry_image_id':image['Id'],
                        'product_images_pulled':0,'product_containers_started':0,'installation_performed':False,
                        'runtime_qualified':False,'production_authorized':False,'l4_ready':False}
                if pull_images:
                    # Reuse the exact signed platform_config exporter with an explicitly bound Docker client.
                    config_code='import runpy,sys; from pathlib import Path; print(runpy.run_path(sys.argv[1])["platform_config"](sys.argv[2],Path(sys.argv[3])))'
                    config_env={**env,'DOCKER_HOST':'unix://'+str(root/'docker.sock'),'DOCKER_CONFIG':str(root/'docker-client')}
                    def read_config(ref):
                        return subprocess.check_output([sys.executable,'-E','-s','-B','-c',config_code,
                            str(release.parent/'poc-image-bom.py'),ref,str(inputs)],cwd=release,env=config_env,
                            stderr=subprocess.PIPE,timeout=600,text=True).strip()
                    images=cold_pull(docker,owned,read_config,bom,image['Id'])
                    result.update(result='PASS_REGISTRY_RESTORE_AND_COLD_PULL',product_images_pulled=len(images),
                                  images_verified=images,product_references_present_before_pull=False,
                                  product_build=False,local_images_retained=True)
            recheck()
            require(not docker('container','ls','--all','--quiet') and not docker('volume','ls','--quiet'), 'registry cleanup inventory mismatch')
            result['owned_registry_removed']=True
            if start_base:
                startup=qualify_base(docker,recheck,inputs,bom,images,functional)
                result.update(result='PASS_AUTONOMOUS_FUNCTIONAL_SMOKE' if functional else 'PASS_AUTONOMOUS_BASE_STARTUP',base_startup=startup,product_containers_started=9,installation_performed=True)
            if capacity:
                # Preserve the completed preceding stage separately, never transfer its PASS.
                path=root/'autonomous-functional-checkpoint.json'
                recheck()
                fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
                with os.fdopen(fd,'w') as stream:
                    json.dump(result,stream,sort_keys=True,indent=2)
                recheck()
                result['capacity_campaign']=qualify_capacity(root,inputs,bom,images,recheck,retain_demo,observed['daemon_id'])
                result.update(result='PASS_AUTONOMOUS_DEMO_RETAINED' if retain_demo else 'PASS_AUTONOMOUS_CAPACITY_CAMPAIGN',capacity_runtime_qualified=True)
            return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('root','support','proof','payload'): p.add_argument(arg,type=Path)
    p.add_argument('--pull-product-images',action='store_true')
    p.add_argument('--start-base',action='store_true')
    p.add_argument('--qualify-functional',action='store_true')
    p.add_argument('--qualify-capacity',action='store_true')
    p.add_argument('--retain-demo',action='store_true')
    a=p.parse_args()
    try:
        report=restore(a.root,a.support,a.proof,a.payload,a.pull_product_images,a.start_base,a.qualify_functional,a.qualify_capacity,a.retain_demo)
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,subprocess.SubprocessError) as exc:
        report={'classification':'ENTERPRISE_GUARDED_REGISTRY_RESTORE_ONLY','source_sha':SOURCE,
                'result':'REFUSED_OR_FAILED','installation_performed':False,'runtime_qualified':False,
                'production_authorized':False,'l4_ready':False,'failure_chain':[]}
        # Never publish raw stderr, command arguments, configuration or exception text.
        for _ in range(5):
            if exc is None: break
            row={'type':type(exc).__name__}
            if isinstance(exc,DockerFailure):
                row.update(phase=exc.phase,exit_code=exc.code,categories=exc.categories)
            elif isinstance(exc,CapacityFailure):
                row.update(phase=exc.phase,error_type=exc.error_type,errno=exc.errno)
            elif isinstance(exc,OSError):
                row.update(errno=exc.errno)
            elif isinstance(exc,subprocess.CalledProcessError):
                row.update(phase='VERIFICATION_OR_IMPORT',exit_code=exc.returncode,categories=error_categories(exc.stderr))
            report['failure_chain'].append(row)
            exc=exc.__context__
        print(json.dumps(report,sort_keys=True,indent=2))
        return 1
    print(json.dumps(report,sort_keys=True,indent=2))
    return 0

if __name__=='__main__': sys.exit(main())
