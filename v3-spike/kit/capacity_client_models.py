"""Provision the two fixed LAB advisory models on a dedicated rootless client.

No CI flags, no product-network attachment, no action tokens, no arbitrary model
or image override. Failed provisioning is not automatically replayed.
"""
import contextlib,json,re,socket,subprocess,time
from pathlib import Path
from pocctl import require,private,CapacityActivationError
from capacity_client_advisory import attest_providers
from model_attestation import IMAGE,SPECS

PORTS=(18134,18135)
NAMES=('v3-client-advisory-a','v3-client-advisory-c')
TRANSIENT=re.compile(r'(^|[^0-9])(502|503|504)([^0-9]|$)|connection timeout|connection reset|unexpected EOF',re.I)

def config():
    return {role:{'endpoint':f'http://127.0.0.1:{port}/v1/chat/completions','model':spec[0]}
        for role,port,spec in zip(('analyst','critic'),PORTS,SPECS)}

def reserve_ports(rows):
    low,high=map(int,Path('/proc/sys/net/ipv4/ip_local_port_range').read_text().split())
    configured=set()
    for row in rows.values():
        for bindings in (row['HostConfig'].get('PortBindings') or {}).values():
            for bind in bindings or []:
                raw=bind.get('HostPort','')
                if raw:configured.add(int(raw))
    require(not configured.intersection(PORTS) and all(not low<=port<=high for port in PORTS),
            'model port overlaps product or ephemeral range')
    with contextlib.ExitStack() as stack:
        for port in PORTS:
            sock=stack.enter_context(socket.socket())
            sock.bind(('127.0.0.1',port))

def image_identity(row):
    require(IMAGE in row.get('RepoDigests',[]) and row.get('Os')=='linux'
            and row.get('Architecture')=='amd64' and re.fullmatch(r'sha256:[a-f0-9]{64}',row.get('Id','')),
            'pinned model image mismatch')
    return row['Id']

def validate_container(row,ident,image_id,port,project,store):
    host=row['HostConfig'];cfg=row['Config']
    require(row['Id']==ident and row['Image']==image_id and row['State']['Status']=='running'
            and cfg['Labels'].get('io.aiops.client-project')==project
            and host['NetworkMode']=='bridge' and set(row['NetworkSettings']['Networks'])=={'bridge'}
            and host['PortBindings']=={'11434/tcp':[{'HostIp':'127.0.0.1','HostPort':str(port)}]}
            and row['NetworkSettings']['Ports']=={'11434/tcp':[{'HostIp':'127.0.0.1','HostPort':str(port)}]}
            and not host['Privileged'] and not host.get('CapAdd')
            and 'ALL' in (host.get('CapDrop') or [])
            and any(s in ('no-new-privileges','no-new-privileges:true') for s in host.get('SecurityOpt') or []),
            'model container identity or isolation mismatch')
    require(not any(item.startswith(('V3_CAPACITY_','AIOPS_INTERNAL_TOKEN=','V3_LAB_TOKEN=','V3_DB_PASSWORD='))
                    for item in cfg.get('Env',[])),'model credential leakage')
    mounts=row['Mounts']
    require(len(mounts)==1 and mounts[0]['Type']=='bind' and mounts[0]['Source']==str(store)
            and mounts[0]['Destination']=='/root/.ollama' and mounts[0]['RW'] is True,'unexpected model storage')
    return True

def start_models(ctl):
    # Lifecycle already attests the actual user's dedicated rootless daemon.
    ctl.capacity_status()
    rows=ctl._capacity_inventory('exited');ctl._capacity_network(rows)
    before=ctl._capacity_binding(rows)
    root=ctl.root
    for name in ('ai-runtime.json','capacity-models.pending.json','capacity-models.verified.json','capacity-model-data'):
        require(not (root/name).exists() and not (root/name).is_symlink(),'model provisioning already attempted')
    def docker(*args,timeout=30):
        return ctl.command(['docker',*args],capture_output=True,text=True,timeout=timeout).stdout.strip()
    def inspect(ident,kind):
        values=json.loads(docker('inspect','--type',kind,ident))
        require(isinstance(values,list) and len(values)==1,'inspect identity')
        return values[0]
    require(set(docker('ps','-aq','--no-trunc').split())=={v['Id'] for v in rows.values()},
            'dedicated daemon contains unrelated containers')
    reserve_ports(rows)
    ctl._capacity_write_once('capacity-models.pending.json',{'classification':'SOURCE_LAB_MODELS_ATTEMPTED','project':ctl.project})
    created=[]
    try:
        docker('pull','--platform','linux/amd64',IMAGE,timeout=420)
        image_id=image_identity(inspect(IMAGE,'image'))
        model_root=root/'capacity-model-data';model_root.mkdir(mode=0o700);private(model_root,directory=True)
        for name,port,spec in zip(NAMES,PORTS,SPECS):
            store=model_root/name;store.mkdir(mode=0o700);private(store,directory=True)
            ident=docker('create','--name',name,'--label','io.aiops.client-project='+ctl.project,
                '--network','bridge','--pull','never','--cap-drop','ALL','--security-opt','no-new-privileges',
                '-e','OLLAMA_NUM_PARALLEL=1','-e','OLLAMA_MAX_LOADED_MODELS=1','-e','OLLAMA_CONTEXT_LENGTH=4096',
                '--mount','type=bind,src='+str(store)+',dst=/root/.ollama',
                '-p',f'127.0.0.1:{port}:11434',image_id)
            require(re.fullmatch(r'[a-f0-9]{64}',ident),'unexpected model container identity')
            created.append(ident)
            docker('start',ident,timeout=60)
            validate_container(inspect(ident,'container'),ident,image_id,port,ctl.project,store)
            require(docker('port',ident,'11434/tcp')==f'127.0.0.1:{port}','model port mismatch')
            for attempt in range(60):
                try:
                    docker('exec',ident,'ollama','list',timeout=5);break
                except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
                    if attempt==59:raise CapacityActivationError('CAPACITY_MODEL_START_TIMEOUT') from None
                    time.sleep(1)
            for attempt in range(3):
                try:
                    docker('exec',ident,'ollama','pull',spec[0],timeout=420);break
                except subprocess.CalledProcessError as exc:
                    if attempt==2 or not TRANSIENT.search((exc.stderr or '')+' '+(exc.stdout or '')):
                        raise CapacityActivationError('CAPACITY_MODEL_PULL_FAILED') from None
                    time.sleep((attempt+1)*15)
        receipts=attest_providers(config(),())
        current=ctl._capacity_inventory('exited');ctl._capacity_network(current)
        require(ctl._capacity_binding(current)==before,'installed product changed')
        for ident,name,port in zip(created,NAMES,PORTS):
            validate_container(inspect(ident,'container'),ident,image_id,port,ctl.project,model_root/name)
        result={'result':'PASS','classification':'SOURCE_LAB_PINNED_MODELS_READY',
                'image_id':image_id,'model_attestations':receipts,'model_containers':dict(zip(NAMES,created)),
                'installed_services_preserved':len(rows),'product_services_started':False,
                'product_network_attached':False,'actions_submitted':0,'production_authorized':False,
                'autonomous_launcher_qualified':False}
        ctl._capacity_write_once('capacity-models.verified.json',result)
        # Config is only published after both model identities are verified.
        ctl._capacity_write_once('ai-runtime.json',config())
        return result
    except BaseException:
        for ident in reversed(created):
            try:docker('rm','-f',ident)
            except (OSError,ValueError,subprocess.SubprocessError):pass
        raise

def managed_models_present(root):
    return any((root/name).exists() or (root/name).is_symlink() for name in
        ('capacity-models.pending.json','capacity-models.verified.json','capacity-model-data'))

def status_models(ctl):
    """Read-only identity check of the provisioned local model containers."""
    from ai_runtime import read_config
    ctl.installed()
    require(ctl.orchestration,'orchestration required')
    root=ctl.root
    for name in ('capacity-models.pending.json','capacity-models.verified.json','ai-runtime.json'):
        private(root/name)
    model_root=root/'capacity-model-data'
    private(model_root,directory=True)
    require(json.loads((root/'capacity-models.pending.json').read_text())==
            {'classification':'SOURCE_LAB_MODELS_ATTEMPTED','project':ctl.project},'model pending identity')
    saved=json.loads((root/'capacity-models.verified.json').read_text())
    require(saved['classification']=='SOURCE_LAB_PINNED_MODELS_READY' and saved['result']=='PASS'
            and saved['product_network_attached'] is False and saved['actions_submitted']==0
            and saved['production_authorized'] is False,'model receipt mismatch')
    ids=saved['model_containers'];image_id=saved['image_id']
    require(set(ids)==set(NAMES) and len(set(ids.values()))==2
            and all(re.fullmatch(r'[a-f0-9]{64}',v) for v in ids.values()),'model receipt identity')
    require(read_config(root)==config(),'managed model configuration changed')
    def docker(*args):
        return ctl.command(['docker',*args],capture_output=True,text=True,timeout=30).stdout.strip()
    def inspect(ident,kind):
        values=json.loads(docker('inspect','--type',kind,ident))
        require(isinstance(values,list) and len(values)==1,'inspect identity')
        return values[0]
    require(image_identity(inspect(image_id,'image'))==image_id,'model image changed')
    for name,port in zip(NAMES,PORTS):
        store=model_root/name;private(store,directory=True)
        row=inspect(ids[name],'container')
        require(row['Name']=='/'+name,'managed model name changed')
        validate_container(row,ids[name],image_id,port,ctl.project,store)
        require(docker('port',ids[name],'11434/tcp')==f'127.0.0.1:{port}','model port changed')
    receipts=attest_providers(config(),())
    require(receipts==saved['model_attestations'],'model manifests changed')
    return {'result':'PASS','classification':'SOURCE_LAB_PINNED_MODELS_VERIFIED',
            'model_containers':ids,'image_id':image_id,'model_attestations':receipts,
            'product_network_attached':False,'actions_submitted':0,'production_authorized':False,
            'inference_performed':False}
