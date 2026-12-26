"""Export exact single-platform registry bytes; not an installer or a signature."""
import hashlib
import os
import shutil
import tempfile
import http.client
import json
from pathlib import Path
import re
import sys

SERVICES = set('postgres core twin evidence policy temporal-postgres temporal worker gamma e17-target'.split())
CAPACITY_SERVICES = SERVICES | {'capacity-client'}
ENTERPRISE_SERVICES = CAPACITY_SERVICES | {'enterprise-owner', 'enterprise-browser'}
CONSOLE_SERVICES = (SERVICES - {'e17-target'}) | {'temporal-ui','prometheus','grafana','alertmanager'}
ENTERPRISE_CONSOLE_SERVICES = ENTERPRISE_SERVICES | CONSOLE_SERVICES
BUSINESS_SERVICES = {'glpi','glpi-db','n8n','n8n-intake','mattermost','mattermost-db','mattermost-callback'}
FULL_ENTERPRISE_SERVICES = ENTERPRISE_CONSOLE_SERVICES | BUSINESS_SERVICES
BUSINESS_PROFILE = 'DISPOSABLE_POC_BUSINESS_ADDON_IMAGE_BOM'
FULL_ENTERPRISE_PROFILE = 'DISPOSABLE_POC_FULL_ENTERPRISE_IMAGE_BOM'
PROFILES = {BUSINESS_PROFILE: BUSINESS_SERVICES,
            FULL_ENTERPRISE_PROFILE: FULL_ENTERPRISE_SERVICES,
            'DISPOSABLE_POC_ENTERPRISE_CONSOLE_IMAGE_BOM': ENTERPRISE_CONSOLE_SERVICES,
            'DISPOSABLE_POC_CONSOLE_IMAGE_BOM': CONSOLE_SERVICES,
            'DISPOSABLE_POC_E17_IMAGE_BOM': SERVICES,
            'DISPOSABLE_POC_E17_CAPACITY_IMAGE_BOM': CAPACITY_SERVICES,
            'DISPOSABLE_POC_ENTERPRISE_IMAGE_BOM': ENTERPRISE_SERVICES}
MANIFESTS = {'application/vnd.oci.image.manifest.v1+json', 'application/vnd.docker.distribution.manifest.v2+json'}
CONFIGS = {'application/vnd.oci.image.config.v1+json', 'application/vnd.docker.container.image.v1+json'}
LAYERS = {'application/vnd.oci.image.layer.v1.tar+gzip', 'application/vnd.docker.image.rootfs.diff.tar.gzip', 'application/vnd.oci.image.layer.v1.tar', 'application/vnd.oci.image.layer.v1.tar+zstd'}
MAX_BLOB = 2 * 1024**3
MAX_TOTAL = 12 * 1024**3


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def valid_digest(value):
    return isinstance(value, str) and re.fullmatch(r'sha256:[a-f0-9]{64}', value) is not None


def parse(raw):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            require(k not in result, 'duplicate JSON key')
            result[k] = v
        return result
    return json.loads(raw, object_pairs_hook=unique)


NOVASHOP_PROFILE = 'DISPOSABLE_NOVASHOP_IMAGE_BOM'
NOVASHOP_SERVICES = frozenset('nova-api nova-nginx nova-postgres nova-redis nova-prometheus nova-blackbox nova-s3 nova-grafana'.split())


def read_bom(raw, *, novashop=False):
    require(len(raw) <= 1024**2, 'oversize BOM')
    bom = parse(raw)
    require(type(novashop) is bool, 'explicit transport scope required')
    profiles = {NOVASHOP_PROFILE: NOVASHOP_SERVICES} if novashop else PROFILES
    require(type(bom['schema_version']) is int and bom['schema_version'] == 1 and bom['classification'] in profiles and bom['production_authorized'] is False, 'wrong LAB BOM')
    require(re.fullmatch(r'[a-f0-9]{40}', bom['source_sha']) and set(bom['images']) == profiles[bom['classification']], 'wrong source or services')
    for service, row in bom['images'].items():
        require(all(valid_digest(row[k]) for k in ('manifest_digest', 'config_digest', 'engine_image_id')), 'invalid digest')
        require(row['reference'] == '127.0.0.1:15080/aiops-v3/' + service + '@' + row['manifest_digest'] and (row['os'], row['architecture']) == ('linux', 'amd64'), 'wrong registry or platform')
    return bom


def merge_enterprise_console(enterprise_raw, console_raw):
    """Combine exact same-source inventories; never resolve conflicting identities."""
    enterprise, console = read_bom(enterprise_raw), read_bom(console_raw)
    require(enterprise['classification'] == 'DISPOSABLE_POC_ENTERPRISE_IMAGE_BOM'
            and console['classification'] == 'DISPOSABLE_POC_CONSOLE_IMAGE_BOM', 'wrong input profiles')
    require(enterprise['source_sha'] == console['source_sha'], 'different candidate sources')
    shared = set(enterprise['images']) & set(console['images'])
    require(shared == SERVICES - {'e17-target'}, 'wrong shared runtime inventory')
    require(all(enterprise['images'][k] == console['images'][k] for k in shared), 'shared image identity mismatch')
    merged = dict(enterprise, classification='DISPOSABLE_POC_ENTERPRISE_CONSOLE_IMAGE_BOM',
                  images={**enterprise['images'], **console['images']})
    return read_bom(json.dumps(merged, sort_keys=True).encode())


def merge_full_enterprise(technical_raw, business_raw):
    """Same-source 17+7 inventory, not a signature or runtime qualification."""
    technical, business = read_bom(technical_raw), read_bom(business_raw)
    require(technical['classification']=='DISPOSABLE_POC_ENTERPRISE_CONSOLE_IMAGE_BOM'
            and business['classification']==BUSINESS_PROFILE, 'wrong input profiles')
    require(technical['source_sha']==business['source_sha'], 'different candidate sources')
    require(not set(technical['images']) & set(business['images']), 'overlapping image roles')
    for b in (technical,business):
        require(set(b)=={'schema_version','classification','source_sha','production_authorized','images'}, 'unexpected BOM fields')
    merged=dict(technical,classification=FULL_ENTERPRISE_PROFILE,
                images={**technical['images'],**business['images']})
    return read_bom(json.dumps(merged,sort_keys=True).encode())



def descriptor(row, media, limit):
    require(set(row) <= {'mediaType', 'digest', 'size', 'annotations'} and row['mediaType'] in media and valid_digest(row['digest']), 'unsupported descriptor')
    require(type(row['size']) is int and 0 < row['size'] <= limit, 'invalid descriptor size')
    return row['digest'], row['size']


def walk(bom, get):
    seen = {}
    def content(service, kind, value, size=None):
        if value in seen:
            require(size is None or seen[value] == size, 'inconsistent size')
        data, length = get(service, kind, value, size)
        require(0 < length <= MAX_BLOB and (size is None or length == size), 'blob size mismatch')
        require(value not in seen or seen[value] == length, 'inconsistent blob')
        seen[value] = length
        require(sum(seen.values()) <= MAX_TOTAL, 'archive too large')
        return data
    for service, row in sorted(bom['images'].items()):
        m = parse(content(service, 'manifests', row['manifest_digest']))
        require(m['schemaVersion'] == 2 and m['mediaType'] in MANIFESTS and set(m) <= {'schemaVersion', 'mediaType', 'config', 'layers', 'annotations'}, 'unsupported manifest')
        config, size = descriptor(m['config'], CONFIGS, 4 * 1024**2)
        require(config == row['config_digest'], 'config differs from BOM')
        cfg = parse(content(service, 'config', config, size))
        require((cfg['os'], cfg['architecture']) == ('linux', 'amd64'), 'unexpected config platform')
        require(isinstance(m['layers'], list) and 0 < len(m['layers']) <= 256, 'invalid layers')
        for layer in m['layers']:
            d, size = descriptor(layer, LAYERS, MAX_BLOB)
            content(service, 'blobs', d, size)
    return seen


def verify(root, expected_bom_sha, *, novashop=False):
    require(valid_digest(expected_bom_sha) and root.is_dir() and not root.is_symlink(), 'invalid root or expected BOM digest')
    require(set(p.name for p in root.iterdir()) == {'image-bom.json', 'blobs'}, 'unexpected root inventory')
    bom_path = root / 'image-bom.json'
    store = root / 'blobs'
    require(bom_path.is_file() and not bom_path.is_symlink() and store.is_dir() and not store.is_symlink(), 'unsafe archive path')
    require(bom_path.stat().st_size <= 1024**2, 'oversize BOM')
    raw = bom_path.read_bytes()
    require(digest(raw) == expected_bom_sha, 'BOM digest mismatch')
    bom = read_bom(raw, novashop=novashop)
    def get(service, kind, value, size):
        path = store / value[7:]
        require(path.is_file() and not path.is_symlink(), 'missing or unsafe blob')
        length = path.stat().st_size
        limit = 1024**2 if kind == 'manifests' else 4 * 1024**2 if kind == 'config' else MAX_BLOB
        require(0 < length <= limit and (size is None or length == size), 'blob size mismatch')
        with path.open('rb') as f:
            require('sha256:' + hashlib.file_digest(f, 'sha256').hexdigest() == value, 'blob digest mismatch')
        return (path.read_bytes() if kind != 'blobs' else None), length
    seen = walk(bom, get)
    require(set(p.name for p in store.iterdir()) == {d[7:] for d in seen}, 'unexpected blob inventory')
    return {'classification': 'V3_NOVASHOP_CONTENT_EXPORT' if novashop else 'V3_E17_CONTENT_EXPORT', 'result': 'PASS', 'source_sha': bom['source_sha'], 'bom_sha256': expected_bom_sha, 'images': len(bom['images']), 'blobs': len(seen), 'bytes': sum(seen.values()), 'production_authorized': False}


def export(bom_path, root, port=15080, *, novashop=False, reuse=None):
    require(bom_path.is_file() and not bom_path.is_symlink() and bom_path.stat().st_size <= 1024**2, 'invalid BOM path')
    raw = bom_path.read_bytes()
    bom = read_bom(raw, novashop=novashop)
    root.mkdir(mode=0o700)
    store = root / 'blobs'
    store.mkdir(mode=0o700)
    total = 0
    def get(service, kind, value, size):
        nonlocal total
        path = store / value[7:]
        if not path.exists() and reuse is not None:
            previous = reuse / 'blobs' / value[7:]
            if previous.is_file() and not previous.is_symlink():
                shutil.copyfile(previous, path)
        if not path.exists():
            limit = 1024**2 if kind == 'manifests' else 4 * 1024**2 if kind == 'config' else size
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
            try:
                endpoint = 'manifests' if kind == 'manifests' else 'blobs'
                conn.request('GET', '/v2/aiops-v3/' + service + '/' + endpoint + '/' + value, headers={'Accept': ', '.join(sorted(MANIFESTS))} if kind == 'manifests' else {})
                resp = conn.getresponse()
                require(resp.status == 200 and resp.getheader('Docker-Content-Digest') == value, 'registry response mismatch')
                if kind == 'manifests':
                    require(resp.getheader('Content-Type', '').split(';')[0] in MANIFESTS, 'registry media type mismatch')
                h = hashlib.sha256()
                length = 0
                with path.open('xb') as f:
                    while chunk := resp.read(1024**2):
                        length += len(chunk)
                        require(length <= limit and total + length <= MAX_TOTAL, 'download exceeds limit')
                        h.update(chunk)
                        f.write(chunk)
                require('sha256:' + h.hexdigest() == value and (size is None or length == size), 'download digest or size mismatch')
                total += length
            finally:
                conn.close()
        return (path.read_bytes() if kind != 'blobs' else None), path.stat().st_size
    walk(bom, get)
    (root / 'image-bom.json').write_bytes(raw)
    return verify(root, digest(raw), novashop=novashop)


def export_incremental(bom_path, destination, baseline, baseline_sha, target_sha, port=15080):
    """Publish a verified new archive by rename; never mutate the baseline.
    Expected BOM digests must come from independently authenticated envelopes.
    Single writer, private destination parent, same filesystem.
    """
    verify(baseline, baseline_sha)
    require(not destination.exists() and not destination.is_symlink(), 'destination already exists')
    require(bom_path.is_file() and not bom_path.is_symlink() and bom_path.stat().st_size <= 1024**2, 'invalid target BOM')
    raw = bom_path.read_bytes()
    require(digest(raw) == target_sha, 'target BOM digest mismatch')
    old = read_bom((baseline / 'image-bom.json').read_bytes())
    new = read_bom(raw)
    require(old['classification'] == new['classification'], 'profile change forbidden')
    with tempfile.TemporaryDirectory(prefix='.oci-stage-', dir=destination.parent) as tmp:
        stage = Path(tmp) / 'archive'
        pinned = Path(tmp) / 'target.json'
        pinned.write_bytes(raw)
        report = export(pinned, stage, port, reuse=baseline)
        verify(stage, target_sha)
        reused = set(p.name for p in (baseline / 'blobs').iterdir()) & set(p.name for p in (stage / 'blobs').iterdir())
        reused_bytes = sum((stage / 'blobs' / name).stat().st_size for name in reused)
        for path in [* (stage / 'blobs').iterdir(), stage / 'image-bom.json', stage / 'blobs', stage]:
            fd = os.open(path, os.O_RDONLY)
            try: os.fsync(fd)
            finally: os.close(fd)
        require(not destination.exists() and not destination.is_symlink(), 'destination already exists')
        os.rename(stage, destination)
        fd = os.open(destination.parent, os.O_RDONLY)
        try: os.fsync(fd)
        finally: os.close(fd)
        return {**report, 'baseline_bom_sha256': baseline_sha,
                'reused_blobs': len(reused), 'downloaded_blobs': report['blobs'] - len(reused),
                'reused_bytes': reused_bytes, 'downloaded_bytes': report['bytes'] - reused_bytes,
                'changed_images': sorted(k for k in new['images'] if old['images'][k] != new['images'][k])}


if __name__ == '__main__':
    if len(sys.argv) == 7 and sys.argv[1] == 'export-incremental':
        _, _, bom, destination, baseline, baseline_sha, target_sha = sys.argv
        print(json.dumps(export_incremental(Path(bom), Path(destination), Path(baseline),
                                            baseline_sha, target_sha), sort_keys=True))
        sys.exit(0)
    mode, first, second = sys.argv[1:]
    if mode == 'export':
        result = export(Path(first), Path(second))
    elif mode == 'verify':
        result = verify(Path(first), second)
    elif mode == 'merge-full':
        result = merge_full_enterprise(Path(first).read_bytes(), Path(second).read_bytes())
    else:
        raise SystemExit('export-incremental BOM NEW_ROOT BASELINE BASELINE_SHA TARGET_SHA | export BOM NEW_ROOT | verify ROOT sha256:EXPECTED_BOM | merge-full TECHNICAL_BOM BUSINESS_BOM')
    print(json.dumps(result, sort_keys=True))
