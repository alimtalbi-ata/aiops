"""Read-only prebuilt runner probe; not an autonomous incident or release qualification."""
import json
from pathlib import Path
import re
import subprocess
import sys
from oci_transport import read_bom

PROBE = r"""
import importlib, json, os, pathlib, sys
# Import-only legacy relay requires a token at module load. Never pass a
# real credential into this networkless probe; no relay/server is started.
assert 'AIOPS_INTERNAL_TOKEN' not in os.environ
os.environ['AIOPS_INTERNAL_TOKEN'] = '0' * 64
root = pathlib.Path('/lab')
assert (root/'source-sha').read_text().strip() == sys.argv[1]
assert pathlib.Path('/.dockerenv').is_file()
sys.path[:0] = ['/app', '/lab/vertical', '/lab/qa']
expected = {'capacity_client_runner':'qa', 'capacity_product_transport':'vertical',
            'capacity_temporal_ci':'qa', 'multidomain_capacity_action_verify':'qa',
            'learned_decision_projection':'vertical'}
for name, directory in expected.items():
    module = importlib.import_module(name)
    assert pathlib.Path(module.__file__).resolve() == root/directory/(name+'.py')
import temporalio
print(json.dumps({'imports':sorted(expected),'source_sha':sys.argv[1]}))
"""


def probe(bom_path, source_sha):
    bom = read_bom(Path(bom_path).read_bytes())
    if (bom['source_sha'] != source_sha
            or bom['classification'] != 'DISPOSABLE_POC_E17_CAPACITY_IMAGE_BOM'
            or not re.fullmatch(r'[a-f0-9]{40}', source_sha)):
        raise ValueError('capacity transport source mismatch')
    row = bom['images']['capacity-client']
    ref = row['reference']
    info, = json.loads(subprocess.check_output(['docker','image','inspect',ref],timeout=30))
    labels = info['Config']['Labels']
    if (ref not in info['RepoDigests'] or labels.get('org.opencontainers.image.revision') != source_sha
            or labels.get('io.aiops.scope') != 'CAPACITY_CLIENT_DISPOSABLE_LAB_ONLY'
            or info['Config']['Entrypoint'] != ['python','/lab/qa/capacity_client_runner.py']):
        raise ValueError('capacity runner identity mismatch')
    result = json.loads(subprocess.check_output(['docker','run','--rm','--pull','never',
        '--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
        '--entrypoint','python',ref,'-I','-B','-c',PROBE,source_sha],timeout=120))
    if result != {'imports':sorted(('capacity_client_runner','capacity_product_transport',
            'capacity_temporal_ci','multidomain_capacity_action_verify','learned_decision_projection')),
            'source_sha':source_sha}:
        raise ValueError('capacity image imports unverified')
    return {'classification':'V3_CAPACITY_PREBUILT_RUNNER_PROBE','result':'PASS',
        'source_sha':source_sha,'reference':ref,'manifest_digest':row['manifest_digest'],
        'config_digest':row['config_digest'],'imports':result['imports'],
        'network':'none','product_build':False,'actions_submitted':0,
        'inference_performed':False,'autonomy_qualified':False,'production_authorized':False}


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('capacity_oci_probe.py VERIFIED_BOM EXPECTED_SOURCE')
    print(json.dumps(probe(sys.argv[1], sys.argv[2]),sort_keys=True))
