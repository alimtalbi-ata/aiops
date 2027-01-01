"""Synthetic differential inventory tests using real OCI verification."""
import json
import tempfile
import unittest
from pathlib import Path
from oci_transport import verify, digest, FULL_ENTERPRISE_PROFILE, FULL_ENTERPRISE_SERVICES
from oci_delta_inventory import inventory


def fixture(root, marker):
    root.mkdir()
    store = root / 'blobs'
    store.mkdir()
    def blob(raw):
        d = digest(raw)
        (store / d[7:]).write_bytes(raw)
        return d
    def desc(raw, media):
        return dict(mediaType=media, digest=blob(raw), size=len(raw))
    cfg = desc(b'{"os":"linux","architecture":"amd64"}', 'application/vnd.oci.image.config.v1+json')
    images = {}
    for role in sorted(FULL_ENTERPRISE_SERVICES):
        layer = desc((marker if role == 'gamma' else 'stable').encode(), 'application/vnd.oci.image.layer.v1.tar')
        media = 'application/vnd.oci.image.manifest.v1+json'
        manifest = blob(json.dumps(dict(schemaVersion=2, mediaType=media, config=cfg, layers=[layer]), sort_keys=True).encode())
        images[role] = dict(manifest_digest=manifest, config_digest=cfg['digest'], engine_image_id=cfg['digest'],
                            reference='127.0.0.1:15080/aiops-v3/'+role+'@'+manifest, os='linux', architecture='amd64')
    raw = json.dumps(dict(schema_version=1, classification=FULL_ENTERPRISE_PROFILE,
                          source_sha='a'*40, production_authorized=False, images=images), sort_keys=True).encode()
    (root/'image-bom.json').write_bytes(raw)
    return digest(raw)


class InventoryTests(unittest.TestCase):
    def test_delta_and_stale_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp)/'a', Path(tmp)/'b'
            old, new = fixture(a, 'old'), fixture(b, 'new')
            before = {p.relative_to(a): p.read_bytes() for p in a.rglob('*') if p.is_file()}
            receipt = verify(a, old)
            self.assertEqual(receipt['bom_profile'], FULL_ENTERPRISE_PROFILE)
            self.assertEqual(receipt['classification'], 'V3_E17_CONTENT_EXPORT')
            self.assertEqual(receipt['images'], 24)
            report = inventory(a, b, old, new)
            self.assertEqual(len(report['added_blobs']), 2)
            self.assertEqual(len(report['removed_blobs']), 2)
            self.assertEqual(len(report['reused_blobs']), 3)
            self.assertFalse(report['production_authorized'])
            self.assertFalse(report['signature_verified'])
            self.assertEqual(before, {p.relative_to(a): p.read_bytes() for p in a.rglob('*') if p.is_file()})
            with self.assertRaises(ValueError):
                inventory(a, b, new, new)
            reverse = inventory(b, a, new, old)
            self.assertEqual(reverse['added_blobs'], report['removed_blobs'])
            (b/'blobs'/report['added_blobs'][0][7:]).write_bytes(b'tampered')
            with self.assertRaises(ValueError):
                inventory(a, b, old, new)


if __name__ == '__main__':
    unittest.main()
