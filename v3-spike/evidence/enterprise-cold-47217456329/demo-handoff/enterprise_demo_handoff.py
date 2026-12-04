"""Private persistent LAB handoff contract. Never creates or removes Docker resources."""
import hashlib
import json
import os
import re
import stat
from pathlib import Path

SOURCE = 'da6a2f48d9cfa4e5a9eb9a8b220f04cf1b1c4d0b'
BOM = 'sha256:6e43e7e5c26991d6f4ebdb13340b57214a4b953aca1a46d7dfbcb497817ac21a'
PROJECT = 'v3-capacity-oci-idle-ci'
SERVICES = set('postgres core twin evidence policy temporal-postgres temporal worker gamma'.split())
VOLUMES = {'postgres-data','temporal-data','gamma-audit'}
NETWORKS = {'backend','edge'}
FILES = {'base-bom.json','bundle/compose.yml','bundle/manifest.json','compose.capacity-lab.yml','poc.env'}
BUNDLE_FILES = {'compose.yml','image-bom.json','README.md','install-ci.py','poc-temporal-boundary-smoke.py','poc-gamma-container-smoke.py','poc-image-bom.py'} | {'sql/'+n for n in ('001_schema.sql','004_operational_model.sql','008_event_idempotency.sql','poc-execution-receipts.sql','poc-seed.sql','poc-seed-expanded.sql','poc-seed-datacenter.sql')}


def require(ok, message):
    if not ok: raise ValueError(message)


def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def private_file(path, uid):
    s=path.lstat()
    require(path.resolve()==path and stat.S_ISREG(s.st_mode) and s.st_uid==uid and s.st_nlink==1 and not s.st_mode&0o077,'unsafe private file')
    return sha(path)


def file_inventory(state, uid):
    s=state.lstat()
    require(state.resolve()==state and stat.S_ISDIR(s.st_mode) and s.st_uid==uid and not s.st_mode&0o077,'unsafe state directory')
    files={name:private_file(state/name,uid) for name in sorted(FILES)}
    manifest=json.loads((state/'bundle/manifest.json').read_bytes())
    require(manifest['source_sha']==SOURCE and manifest['production_authorized'] is False and set(manifest['files'])==BUNDLE_FILES,'bundle manifest scope')
    require({p.relative_to(state/'bundle').as_posix() for p in (state/'bundle').rglob('*') if p.is_file()}==BUNDLE_FILES|{'manifest.json'},'bundle inventory mismatch')
    base=json.loads((state/'base-bom.json').read_bytes())
    require(base==json.loads((state/'bundle/image-bom.json').read_bytes()) and base['source_sha']==SOURCE and base['classification']=='DISPOSABLE_POC_IMAGE_BOM' and base['production_authorized'] is False and set(base['images'])==SERVICES,'base BOM mismatch')
    for name,digest in manifest['files'].items():
        p=state/'bundle'/name
        require(p.is_relative_to(state/'bundle') and p.resolve()==p and p.is_file() and not p.is_symlink() and re.fullmatch(r'[a-f0-9]{64}',digest) and sha(p)==digest,'bundle file mismatch')
        files['bundle/'+name]=digest
    return files


def campaign_ok(report):
    require(report['classification']=='V3_OCI_CAPACITY_BOUNDED_CAMPAIGN' and report['result']=='PASS' and report['source_sha']==SOURCE and report['bom_sha256']==BOM and report['production_authorized'] is False and report['l4_ready'] is False,'campaign scope mismatch')
    require(report['services_preserved']==9 and report['recovered']==report['learned']==report['negative_escalated']==report['recurrences']==3 and report['gamma_browser_readback']=='PASS' and report['readback_inference_performed'] is False and report['readback_workflow_submissions']==0,'campaign evidence mismatch')


def identities(containers, volumes, networks):
    require(set(containers)==SERVICES and set(volumes)==VOLUMES and set(networks)==NETWORKS,'resource coverage mismatch')
    ids={k:v['id'] for k,v in containers.items()}
    require(len(set(ids.values()))==9 and all(re.fullmatch(r'[a-f0-9]{64}',v) for v in ids.values()),'container identities invalid')
    require(len(set(networks.values()))==2 and all(re.fullmatch(r'[a-f0-9]{64}',v) for v in networks.values()),'network identities invalid')
    require(all(isinstance(v,str) and v for v in volumes.values()),'volume identities invalid')
    return {'containers':ids,'volumes':dict(volumes),'networks':dict(networks)}


def build_handoff(state, uid, daemon_id, containers, volumes, networks, campaign):
    campaign_ok(campaign)
    require(all(v['healthy'] is True and v['running'] is True for v in containers.values()),'deployment not healthy')
    require(isinstance(daemon_id,str) and re.fullmatch(r'[a-f0-9-]{36}',daemon_id),'invalid daemon identity')
    return {'classification':'ENTERPRISE_PRIVATE_DEMO_HANDOFF_V1','source_sha':SOURCE,'bom_sha256':BOM,'project':PROJECT,'daemon_id':daemon_id,'resources':identities(containers,volumes,networks),'file_sha256':file_inventory(state,uid),'campaign_sha256':hashlib.sha256(json.dumps(campaign,sort_keys=True,separators=(',',':')).encode()).hexdigest(),'production_authorized':False,'l4_ready':False,'new_actions_authorized':False}


def verify_handoff(handoff,state,uid,daemon_id,containers,volumes,networks):
    require(handoff['classification']=='ENTERPRISE_PRIVATE_DEMO_HANDOFF_V1' and handoff['source_sha']==SOURCE and handoff['bom_sha256']==BOM and handoff['project']==PROJECT and handoff['production_authorized'] is False and handoff['l4_ready'] is False and handoff['new_actions_authorized'] is False,'handoff scope mismatch')
    require(handoff['daemon_id']==daemon_id,'daemon identity mismatch')
    require(handoff['resources']==identities(containers,volumes,networks),'resource identity mismatch')
    require(handoff['file_sha256']==file_inventory(state,uid),'deployment file mismatch')


def lifecycle(operation, verify, compose, recheck, gamma_probe):
    """Only called by a future daemon-bound, lease-holding adapter. No recreate/down/prune."""
    require(operation in ('status','stop','start'),'unsupported lifecycle operation')
    recheck(); before=verify(); recheck()
    require(set(before)==SERVICES,'service coverage mismatch')
    if operation=='stop':
        compose('stop','--timeout','20')
    elif operation=='start':
        require(all(v['running'] is False for v in before.values()),'start requires stopped project')
        compose('start','--wait','--wait-timeout','300')
    recheck(); after=verify(); recheck()
    require(set(after)==SERVICES and {k:v['id'] for k,v in after.items()}=={k:v['id'] for k,v in before.items()},'service identities changed')
    if operation=='stop': require(all(v['running'] is False for v in after.values()),'stop incomplete')
    if operation=='start':
        require(all(v['running'] is True and v['healthy'] is True for v in after.values()),'start incomplete')
        gamma_probe();recheck()
    return {'classification':'ENTERPRISE_DEMO_LIFECYCLE_CONTRACT','operation':operation,'services':len(after),'running':sum(v['running'] is True for v in after.values()),'production_authorized':False,'new_actions_authorized':False,'l4_ready':False}
