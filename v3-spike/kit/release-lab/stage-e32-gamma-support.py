"""Prepare immutable optional GAMMA archive support before signing, not an installer."""
import argparse
import hashlib
import importlib
import json
from pathlib import Path
import sys

# Source tree: release-lab is adjacent to multiconsole. Local standalone QA
# can also place the existing renderer and projection beside this script.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'multiconsole'))
ARCHIVE_SHA = '83ff7e474130dbfbe990240577be3a7a901c2933f2d2b428593e049bc21d027a'
PAGE_SHA = 'f629e2658b4ecef4bef97f0d335dac3989ac3d27fea154e980b77bea56aaf770'
OVERLAY = b'# Explicit historical LAB profile; stage the signed page in gamma-audit before use.\nservices:\n  gamma:\n    environment:\n      AIOPS_V3_GAMMA_E32_ARCHIVE_LAB: "1"\n'


def stage(archive, output):
    archive, output = Path(archive), Path(output)
    if output.exists() or output.is_symlink() or not output.parent.is_dir():
        raise ValueError('fresh support directory required')
    if archive.is_symlink() or not archive.is_file() or archive.stat().st_size != 12173:
        raise ValueError('exact original archive required')
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE_SHA:
        raise ValueError('original archive SHA mismatch')
    page = importlib.import_module('e32-gamma-archive').render(archive).encode('utf-8')
    if len(page) != 6017 or hashlib.sha256(page).hexdigest() != PAGE_SHA:
        raise ValueError('historical page SHA mismatch')
    contents = {'e32-cache-archive.html': page, 'compose.gamma-e32-archive-lab.yml': OVERLAY}
    output.mkdir(mode=0o700)
    for name, data in contents.items():
        with (output/name).open('xb') as f:
            f.write(data)
        (output/name).chmod(0o600)
    return {'classification': 'V3_E32_GAMMA_SIGNING_SUPPORT_STAGED_ONLY', 'result': 'PASS',
            'historical_source_sha': '559d6863cefb941b1b184ed08600509214844cbf',
            'archive_sha256': ARCHIVE_SHA, 'files': {n: hashlib.sha256(v).hexdigest() for n,v in contents.items()},
            'default_compose_modified': False, 'signed': False, 'installed': False,
            'production_authorized': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    print(json.dumps(stage(a.archive, a.output), sort_keys=True, indent=2))
