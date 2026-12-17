"""Advisory-only client handoff on an already verified, isolated source LAB."""
import json,re,sys
from pathlib import Path
from urllib.parse import urlsplit
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'vertical'))
from ai_runtime import read_config,provider_pair
from model_attestation import SPECS,attest
from pocctl import private,require,GUARD_DIRS

def attest_providers(config,product_ports,*,attestor=attest):
    pair=provider_pair(config,product_ports)
    receipts=[]
    for provider,spec in zip(pair,SPECS):
        require(provider['model']==spec[0],'unexpected model role')
    for provider,spec in zip(pair,SPECS):
        receipts.append(attestor(urlsplit(provider['endpoint']).port,*spec))
    return receipts

def loopback_port(raw):
    m=re.fullmatch(r'127\.0\.0\.1:([0-9]{4,5})',raw)
    require(m is not None and 1024<=int(m[1])<=65535 and int(m[1]) not in (7770,7777,7790),'unsafe product port')
    return int(m[1])

def running_profile(ctl):
    ctl.installed()
    require(ctl.orchestration,'orchestration required')
    for name in ('capacity.env','capacity-activation.pending','capacity-activation.verified.json'):
        private(ctl.root/name)
    private(ctl.root/'policy-capacity',directory=True)
    require(not any((ctl.root/n).exists() or (ctl.root/n).is_symlink() for n in GUARD_DIRS),
            'guarded collector incompatible with capacity advisory')
    rows=ctl._capacity_inventory('running')
    ctl._capacity_network(rows)
    current=ctl._capacity_binding(rows)
    require(json.loads((ctl.root/'capacity-activation.verified.json').read_text())==current,
            'activation binding changed')
    if (ctl.root/'capacity-resume.pending').exists() or (ctl.root/'capacity-resume.pending').is_symlink():
        private(ctl.root/'capacity-resume.pending')
        private(ctl.root/'capacity-resume.verified.json')
        require(json.loads((ctl.root/'capacity-resume.verified.json').read_text())==current,
                'resume binding changed')
    if (ctl.root/'capacity-reopen.pending').exists() or (ctl.root/'capacity-reopen.pending').is_symlink():
        private(ctl.root/'capacity-reopen.pending')
        private(ctl.root/'capacity-reopen.verified.json')
        require(json.loads((ctl.root/'capacity-reopen.verified.json').read_text())==current,
                'reopen binding changed')
    roles=dict(line.split('=',1) for line in (ctl.root/'capacity.env').read_text().splitlines())
    ctl._capacity_roles(rows,roles)
    require(ctl.health()['result']=='PASS','services unhealthy')
    ports={}
    for service,internal in (('core',810),('twin',811),('evidence',812),('policy',813),('temporal-ui',8080)):
        raw=ctl.compose(['port',service,str(internal)],capture_output=True,text=True,timeout=20).stdout.strip()
        ports[service]=loopback_port(raw)
    require(len(set(ports.values()))==len(ports),'product port collision')
    config=read_config(ctl.root)
    require(config is not None,'explicit AI config required')
    receipts=attest_providers(config,tuple(ports.values()))
    # Existing explicitly configured advisory providers remain supported.
    # A provisioned kit must instead preserve its exact bound owner identities.
    from capacity_client_models import managed_models_present,status_models
    if managed_models_present(ctl.root):
        managed=status_models(ctl)
        require(managed['model_attestations']==receipts,'managed model attestation mismatch')
    return ports,config,receipts
