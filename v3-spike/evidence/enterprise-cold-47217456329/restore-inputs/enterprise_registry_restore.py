#!/usr/bin/env python3
"""Bounded LAB registry restoration. No product containers or production authorization."""
import argparse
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

PORT = 15080
SCOPE = 'ENTERPRISE_RESTORE_DISPOSABLE_LAB_ONLY'


def verify_registry(row, cid, name, image_id, session):
    require(row['Id'] == cid and row['Name'] == '/' + name and row['Image'] == image_id, 'registry identity mismatch')
    cfg, host = row['Config'], row['HostConfig']
    require(cfg['Image'] == TRUST['registry'] and cfg['Labels']['io.aiops.scope'] == SCOPE
            and cfg['Labels']['io.aiops.restore-session'] == session, 'registry ownership mismatch')
    require(host['Privileged'] is False and not host.get('Binds') and not host.get('Devices')
            and host['NetworkMode'] == 'bridge', 'unsafe registry configuration')
    require(host['PortBindings'] == {'5000/tcp':[{'HostIp':'127.0.0.1','HostPort':str(PORT)}]}, 'registry exposure mismatch')
    require(all(x['Type']=='volume' and x['Destination']=='/var/lib/registry' for x in row['Mounts'])
            and len(row['Mounts'])==1, 'registry storage mismatch')
    require(row['State']['Running'] is True, 'registry not running')


def checked_mutation(recheck, operation):
    recheck()
    result = operation()
    recheck()
    return result


def restore(root, support, proof, payload):
    require(os.getuid()!=0,'ROOT_USER_REFUSED')
    with verified_inputs(support,proof,payload) as (inputs, verified):
        require(verified['payload_verified'] is True and verified['content_receipt']['blobs']==92
                and verified['content_receipt']['images']==13, 'full payload required')
        with guarded_session(root) as (observed, recheck):
            require(observed['daemon_id']!=TRUST['producer'],'producer daemon refused')
            cli = next((p for p in (Path('/usr/bin/docker'),Path('/usr/local/bin/docker')) if p.is_file()),None)
            require(cli is not None,'Docker CLI missing')
            env={'PATH':'/usr/bin:/bin:/usr/local/bin','HOME':str(root),'LANG':'C','LC_ALL':'C'}
            def docker(*args):
                return subprocess.check_output([str(cli),'--config',str(root/'docker-client'),
                    '--host','unix://'+str(root/'docker.sock'),*args],env=env,cwd=root,
                    stdin=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=600,text=True).strip()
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
            cid=None
            def owned():
                recheck()
                verify_registry(json.loads(docker('container','inspect',cid))[0],cid,name,image['Id'],session)
                recheck()
            try:
                # Save the created ID before the post-operation guard, so failures never target a name.
                recheck()
                cid=docker('run','-d','--pull','never','--name',name,'--network','bridge',
                           '--label','io.aiops.scope='+SCOPE,'--label','io.aiops.restore-session='+session,
                           '-p','127.0.0.1:'+str(PORT)+':5000/tcp',TRUST['registry'])
                require(re.fullmatch(r'[a-f0-9]{64}',cid),'invalid registry container id')
                owned()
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
            finally:
                # Never remove by name or clean up when identity/ownership cannot be established.
                if cid is not None and re.fullmatch(r'[a-f0-9]{64}',cid):
                    owned()
                    mutate('container','rm','-f','-v',cid)
            recheck()
            require(not docker('container','ls','--all','--quiet') and not docker('volume','ls','--quiet'), 'registry cleanup inventory mismatch')
            result['owned_registry_removed']=True
            return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('root','support','proof','payload'): p.add_argument(arg,type=Path)
    a=p.parse_args()
    print(json.dumps(restore(a.root,a.support,a.proof,a.payload),sort_keys=True,indent=2))

if __name__=='__main__': main()
