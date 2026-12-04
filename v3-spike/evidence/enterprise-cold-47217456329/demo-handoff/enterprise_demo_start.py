"""Start only the nine existing, previously verified LAB containers."""
import re
import subprocess
import time
import json
from enterprise_demo_handoff import SERVICES, require

# Exact dependencies of the signed base Compose template. No new container.
ORDER=('postgres','temporal-postgres','core','twin','evidence','policy','temporal','worker','gamma')

class StartFailure(RuntimeError):
    def __init__(self, service, phase, code=None, categories=()):
        super().__init__('existing LAB container startup failed')
        self.service,self.phase,self.code,self.categories=service,phase,code,list(categories)


def categories(stderr):
    raw=stderr.decode('utf-8','replace') if isinstance(stderr,bytes) else (stderr or '')
    raw=raw[:65536].lower()
    patterns={'PORT_BIND':('address already in use','port is already allocated','failed to bind'),
              'CGROUP':('cgroup','delegation'),'OCI_RUNTIME':('oci runtime','shim task','runc'),
              'NETWORK':('network','rootlesskit','slirp4netns'),'PERMISSION':('permission denied','operation not permitted'),
              'STORAGE':('mount','no space left'),'NOT_FOUND':('no such container','not found')}
    return [k for k,terms in patterns.items() if any(t in raw for t in terms)] or ['UNCLASSIFIED']


def start_existing(docker, verify, recheck, timeout=300, interval=2):
    recheck();before=verify();recheck()
    require(set(before)==SERVICES and set(ORDER)==SERVICES,'startup inventory mismatch')
    ids={k:v['id'] for k,v in before.items()}
    require(len(set(ids.values()))==9 and all(re.fullmatch(r'[a-f0-9]{64}',v) for v in ids.values()),'startup identity mismatch')
    require(all(v['running'] is False for v in before.values()),'startup requires stopped containers')
    completed=[]
    for service in ORDER:
        recheck();current=verify();recheck()
        require({k:v['id'] for k,v in current.items()}==ids,'startup identity changed')
        require(all(v['running'] is (k in completed) and (k not in completed or v['healthy'] is True) for k,v in current.items()),'unexpected startup state')
        cid=ids[service]
        try:
            docker('container','start',cid)
        except subprocess.CalledProcessError as exc:
            raise StartFailure(service,'container_start',exc.returncode,categories(exc.stderr)) from None
        recheck();deadline=time.monotonic()+timeout
        while True:
            try:
                row,=json.loads(docker('container','inspect',cid))
            except subprocess.CalledProcessError as exc:
                raise StartFailure(service,'container_inspect',exc.returncode,categories(exc.stderr)) from None
            require(row['Id']==cid,'startup inspected wrong container')
            state=row['State'];health=state.get('Health',{}).get('Status')
            if state['Running'] is True and health=='healthy':break
            if state['Running'] is not True:raise StartFailure(service,'container_exited',state.get('ExitCode'))
            if time.monotonic()>=deadline:raise StartFailure(service,'health_timeout')
            time.sleep(interval);recheck()
        recheck();completed.append(service)
    recheck();after=verify();recheck()
    require({k:v['id'] for k,v in after.items()}==ids and all(v['healthy'] is True and v['running'] is True for v in after.values()),'final startup state mismatch')
