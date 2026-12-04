"""Cold pull exact signed Enterprise image references while the registry is owned."""
import json
import re
from enterprise_restore_inputs import SOURCE, ROLES, require

DIGEST = re.compile(r'sha256:[a-f0-9]{64}')
SCOPES = {'enterprise-owner':'ENTERPRISE_PROXY_DISPOSABLE_LAB_ONLY',
          'enterprise-browser':'ENTERPRISE_PROXY_BROWSER_DISPOSABLE_LAB_ONLY'}


def expected_images(bom):
    require(bom['classification']=='DISPOSABLE_POC_ENTERPRISE_IMAGE_BOM' and bom['source_sha']==SOURCE
            and bom['production_authorized'] is False and set(bom['images'])==ROLES, 'foreign BOM')
    for role,row in bom['images'].items():
        require(row['os']=='linux' and row['architecture']=='amd64' and
                all(DIGEST.fullmatch(row[k]) for k in ('manifest_digest','config_digest','engine_image_id')),
                'invalid image metadata')
        require(row['reference']=='127.0.0.1:15080/aiops-v3/'+role+'@'+row['manifest_digest'], 'invalid image reference')
    return bom['images']


def verify_local(role, row, info, config_digest):
    require(info['Os']=='linux' and info['Architecture']=='amd64' and row['reference'] in info['RepoDigests'], 'local image reference/platform mismatch')
    require(DIGEST.fullmatch(info['Id']) and config_digest==row['config_digest'], 'local image config mismatch')
    if role in SCOPES:
        labels=info['Config']['Labels']
        require(labels['org.opencontainers.image.revision']==SOURCE and labels['io.aiops.scope']==SCOPES[role], 'appliance identity mismatch')
    return {**row,'cold_engine_image_id':info['Id']}


def cold_pull(docker, owned, read_config, bom, registry_id):
    rows=expected_images(bom)
    def inventory():
        return set(docker('image','ls','--all','--quiet','--no-trunc').splitlines())
    owned()
    require(inventory()=={registry_id}, 'unexpected initial image inventory')
    images={}
    for role,row in sorted(rows.items()):
        ref=row['reference']
        owned()
        docker('pull','--platform','linux/amd64',ref)
        owned()
        config=read_config(ref)
        owned()
        info=json.loads(docker('image','inspect',ref))[0]
        images[role]=verify_local(role,row,info,config)
    for role,row in rows.items():
        owned()
        info=json.loads(docker('image','inspect',row['reference']))[0]
        require(info['Id']==images[role]['cold_engine_image_id'] and row['reference'] in info['RepoDigests'], 'image changed after pull')
    owned()
    require(inventory()=={registry_id}|{row['cold_engine_image_id'] for row in images.values()}, 'unexpected final image inventory')
    owned()
    return images
