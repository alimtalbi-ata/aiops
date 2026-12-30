"""Loopback registry fixture with real HTTP; no Docker or production data."""
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import shutil
from pathlib import Path
import tempfile
import threading
import unittest
from oci_transport import SERVICES, CAPACITY_SERVICES, ENTERPRISE_SERVICES, CONSOLE_SERVICES, ENTERPRISE_CONSOLE_SERVICES, FULL_ENTERPRISE_PROFILE, FULL_ENTERPRISE_SERVICES, merge_enterprise_console, digest, export, verify, read_bom


def encoded(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':')).encode()


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = {}
        self.requests = []
        config = encoded({'os': 'linux', 'architecture': 'amd64'})
        layer = b'synthetic-layer-bytes'
        cfg, ld = digest(config), digest(layer)
        self.store[cfg] = config
        self.store[ld] = layer
        manifest = encoded({'schemaVersion': 2, 'mediaType': 'application/vnd.oci.image.manifest.v1+json', 'config': {'mediaType': 'application/vnd.oci.image.config.v1+json', 'digest': cfg, 'size': len(config)}, 'layers': [{'mediaType': 'application/vnd.oci.image.layer.v1.tar+gzip', 'digest': ld, 'size': len(layer)}]})
        self.md = digest(manifest)
        self.ld = ld
        self.store[self.md] = manifest
        self.bom = {'schema_version': 1, 'classification': 'DISPOSABLE_POC_E17_IMAGE_BOM', 'source_sha': 'a'*40, 'production_authorized': False, 'images': {s: {'reference': '127.0.0.1:15080/aiops-v3/'+s+'@'+self.md, 'manifest_digest': self.md, 'config_digest': cfg, 'engine_image_id': cfg, 'os': 'linux', 'architecture': 'amd64'} for s in SERVICES}}
        self.bom_path = self.root/'bom.json'
        self.bom_path.write_bytes(encoded(self.bom))
        owner = self
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                owner.requests.append(self.path)
                key = self.path.rsplit('/', 1)[-1]
                if key not in owner.store:
                    self.send_error(404); return
                raw = owner.store[key]
                self.send_response(200)
                self.send_header('Docker-Content-Digest', key)
                self.send_header('Content-Type', 'application/vnd.oci.image.manifest.v1+json' if '/manifests/' in self.path else 'application/octet-stream')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers(); self.wfile.write(raw)
            def log_message(self, *_): pass
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join, 2)
        self.addCleanup(self.server.shutdown)
        self.bundle = self.root/'bundle'

    def run_export(self):
        return export(self.bom_path, self.bundle, self.server.server_port)

    def verify_bundle(self):
        return verify(self.bundle, digest(self.bom_path.read_bytes()))

    def test_incremental_archive(self):
        from oci_transport import export_incremental
        self.run_export()
        base_sha = digest(self.bom_path.read_bytes())
        self.requests.clear()
        same = self.root / 'same'
        report = export_incremental(self.bom_path, same, self.bundle, base_sha, base_sha, self.server.server_port)
        self.assertEqual((report['reused_blobs'], report['downloaded_blobs'], report['changed_images']), (3, 0, []))
        self.assertEqual((report['reused_bytes'], report['downloaded_bytes']), (report['bytes'], 0))
        self.assertEqual(self.requests, [])
        layer = b'new gamma layer'
        ld = digest(layer)
        self.store[ld] = layer
        manifest = json.loads(self.store[self.md])
        manifest['layers'][0].update(digest=ld, size=len(layer))
        raw = encoded(manifest)
        md = digest(raw)
        self.store[md] = raw
        self.bom['source_sha'] = 'b'*40
        self.bom['images']['gamma'].update(manifest_digest=md, reference='127.0.0.1:15080/aiops-v3/gamma@'+md)
        self.bom_path.write_bytes(encoded(self.bom))
        target_sha = digest(self.bom_path.read_bytes())
        target = self.root / 'updated'
        report = export_incremental(self.bom_path, target, self.bundle, base_sha, target_sha, self.server.server_port)
        self.assertEqual((report['reused_blobs'], report['downloaded_blobs'], report['changed_images']), (3, 2, ['gamma']))
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(report['downloaded_bytes'], len(layer) + len(raw))
        self.assertEqual(report['reused_bytes'], verify(self.bundle, base_sha)['bytes'])
        self.assertEqual(report['bytes'], report['reused_bytes'] + report['downloaded_bytes'])
        verify(target, target_sha)
        verify(self.bundle, base_sha)
        from oci_delta_inventory import inventory
        delta = inventory(self.bundle, target, base_sha, target_sha)
        self.assertEqual(set(delta["added_blobs"]), {ld, md})
        self.assertEqual(len(delta["reused_blobs"]), 3)
        self.assertEqual(delta["removed_blobs"], [])
        self.assertEqual(delta["added_bytes"], len(layer) + len(raw))
        self.assertFalse(delta["signature_verified"])
        self.assertFalse(delta["production_authorized"])
        from oci_delta_pack import pack_delta
        import tarfile
        archive = self.root / "delta.tar"
        packed = pack_delta(self.bundle, target, archive, base_sha, target_sha)
        with tarfile.open(archive, "r:") as tar:
            self.assertEqual(tar.getnames(), ["delta.json", "image-bom.json"] +
                             ["blobs/" + d[7:] for d in delta["added_blobs"]])
        second = self.root / "delta-repeat.tar"
        self.assertEqual(packed, pack_delta(self.bundle, target, second, base_sha, target_sha))
        self.assertEqual(archive.read_bytes(), second.read_bytes())
        with self.assertRaises(FileExistsError):
            pack_delta(self.bundle, target, archive, base_sha, target_sha)
        self.assertFalse(packed["signature_verified"])

        # Exercise the actual operator entrypoint against the same OCI fixture.
        import subprocess
        cli = Path(__file__).with_name("aiops")
        def run_cli(*args):
            return subprocess.run(["bash", str(cli), *map(str, args)],
                                  capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(run_cli("delta-inventory", self.bundle, target).stdout), delta)
        cli_archive = self.root / "cli-delta.tar"
        self.assertEqual(json.loads(run_cli("delta-pack", self.bundle, target, cli_archive).stdout), packed)
        self.assertEqual(cli_archive.read_bytes(), archive.read_bytes())
        with self.assertRaises(subprocess.CalledProcessError):
            run_cli("delta-pack", self.bundle, target, cli_archive)
        with self.assertRaises(subprocess.CalledProcessError):
            run_cli("delta-reconstruct", self.bundle)

        # Real detached Ed25519 signature, using disposable test-only keys.
        from oci_delta_signature import create
        key = self.root / "delta-key.pem"
        pub = self.root / "delta-public.der"
        stmt = self.root / "delta-statement.json"
        sig = self.root / "delta.sig"
        def openssl(*args):
            subprocess.run(["openssl", *map(str, args)], check=True, capture_output=True)
        openssl("genpkey", "-algorithm", "ED25519", "-out", key)
        openssl("pkey", "-in", key, "-pubout", "-outform", "DER", "-out", pub)
        # Signed FULL Enterprise contract uses complete role inventories.
        # Keep the original ten-role loopback fixture for unsigned reconstruction.
        def full_copy(source, destination):
            shutil.copytree(source, destination)
            path = destination / "image-bom.json"
            bom = json.loads(path.read_bytes())
            bom["classification"] = FULL_ENTERPRISE_PROFILE
            for role in FULL_ENTERPRISE_SERVICES - set(bom["images"]):
                row = bom["images"]["worker"]
                bom["images"][role] = dict(row, reference=
                    "127.0.0.1:15080/aiops-v3/" + role + "@" + row["manifest_digest"])
            path.write_bytes(encoded(bom))
            return digest(path.read_bytes())

        full_base = self.root / "full-baseline"
        full_target = self.root / "full-target"
        full_base_sha = full_copy(self.bundle, full_base)
        full_target_sha = full_copy(target, full_target)
        full_archive = self.root / "full-delta.tar"
        full_packed = pack_delta(full_base, full_target, full_archive, full_base_sha, full_target_sha)
        pins = ("b"*40, "a"*64, full_base_sha, full_target_sha,
                full_packed["archive_sha256"], full_packed["delta_sha256"],
                digest(b"synthetic target statement"))
        create(stmt, *pins)
        openssl("pkeyutl", "-sign", "-inkey", key, "-rawin", "-in", stmt, "-out", sig)
        signed_dest = self.root / "signed-restored"
        args = (full_base, full_archive, signed_dest, stmt, sig, pub,
                digest(pub.read_bytes()), *pins)
        signed_receipt = json.loads(run_cli("delta-reconstruct", *args).stdout)
        self.assertTrue(signed_receipt["signature_verified"])
        self.assertFalse(signed_receipt["activated"])
        self.assertFalse(signed_receipt["target_support_admitted"])
        self.assertEqual(signed_receipt["images"], 24)
        self.assertFalse(signed_receipt["production_authorized"])
        self.assertEqual(verify(signed_dest, full_target_sha), verify(full_target, full_target_sha))
        bad_dest = self.root / "bad-signature"
        sig.write_bytes(b"\x00"*64)
        with self.assertRaises(subprocess.CalledProcessError) as error:
            run_cli("delta-reconstruct", *args[:2], bad_dest, *args[3:])
        self.assertIn("invalid signature", error.exception.stderr)
        self.assertFalse(bad_dest.exists())

        from oci_delta_unpack import reconstruct
        restored = self.root / "restored"
        receipt = reconstruct(self.bundle, archive, restored, base_sha, target_sha, packed["archive_sha256"])
        self.assertFalse(receipt["activated"])
        self.assertEqual(verify(restored, target_sha), verify(target, target_sha))
        for p in (target / "blobs").iterdir():
            self.assertEqual(p.read_bytes(), (restored / "blobs" / p.name).read_bytes())
        rejected = self.root / "rejected-delta"
        with self.assertRaises(ValueError):
            reconstruct(self.bundle, archive, rejected, base_sha, target_sha, "sha256:" + "0"*64)
        self.assertFalse(rejected.exists())
        self.assertFalse(list(self.root.glob(".delta-stage-*")))
        with self.assertRaises(ValueError):
            reconstruct(self.bundle, archive, restored, base_sha, target_sha, packed["archive_sha256"])
        verify(self.bundle, base_sha)
        with self.assertRaises(ValueError):
            inventory(self.bundle, target, target_sha, target_sha)
        self.store[ld] = b'corrupt'
        failed = self.root / 'failed'
        with self.assertRaises(ValueError):
            export_incremental(self.bom_path, failed, self.bundle, base_sha, target_sha, self.server.server_port)
        self.assertFalse(failed.exists())
        self.assertFalse(list(self.root.glob('.oci-stage-*')))
        verify(self.bundle, base_sha)
        with self.assertRaises(ValueError):
            export_incremental(self.bom_path, target, self.bundle, base_sha, target_sha, self.server.server_port)
        verify(target, target_sha)

    def test_roundtrip(self):
        r = self.run_export()
        self.assertEqual((r['images'], r['blobs'], len(self.requests)), (10, 3, 3))
        self.assertEqual(self.verify_bundle(), r)

    def test_capacity_roundtrip(self):
        self.bom['classification'] = 'DISPOSABLE_POC_E17_CAPACITY_IMAGE_BOM'
        self.bom['images']['capacity-client'] = dict(self.bom['images']['worker'],
            reference='127.0.0.1:15080/aiops-v3/capacity-client@'+self.md)
        self.bom_path.write_bytes(encoded(self.bom))
        r = self.run_export()
        self.assertEqual((r['images'], r['blobs'], len(self.requests)), (11, 3, 3))
        self.assertEqual(self.verify_bundle(), r)
        self.assertEqual(set(read_bom(self.bom_path.read_bytes())['images']), CAPACITY_SERVICES)

    def test_capacity_profile_is_exact_and_cannot_downgrade(self):
        self.bom['classification'] = 'DISPOSABLE_POC_E17_CAPACITY_IMAGE_BOM'
        with self.assertRaises(ValueError): read_bom(encoded(self.bom))
        self.bom['images']['capacity-client'] = dict(self.bom['images']['worker'],
            reference='127.0.0.1:15080/aiops-v3/capacity-client@'+self.md)
        read_bom(encoded(self.bom))
        self.bom['classification'] = 'DISPOSABLE_POC_E17_IMAGE_BOM'
        with self.assertRaises(ValueError): read_bom(encoded(self.bom))
        self.bom['classification'] = 'DISPOSABLE_POC_E17_CAPACITY_IMAGE_BOM'
        self.bom['images']['foreign'] = self.bom['images'].pop('capacity-client')
        with self.assertRaises(ValueError): read_bom(encoded(self.bom))

    def enterprise_bom(self):
        bom = copy.deepcopy(self.bom)
        bom['classification'] = 'DISPOSABLE_POC_ENTERPRISE_IMAGE_BOM'
        for service in ENTERPRISE_SERVICES - SERVICES:
            bom['images'][service] = dict(bom['images']['worker'],
                reference='127.0.0.1:15080/aiops-v3/'+service+'@'+self.md)
        return bom

    def console_bom(self):
        bom = copy.deepcopy(self.bom)
        bom['classification'] = 'DISPOSABLE_POC_CONSOLE_IMAGE_BOM'
        bom['images'].pop('e17-target')
        for role in CONSOLE_SERVICES - SERVICES:
            bom['images'][role] = dict(bom['images']['worker'],
                reference='127.0.0.1:15080/aiops-v3/'+role+'@'+self.md)
        return bom

    def test_unified_roundtrip_and_conflict_rejection(self):
        enterprise, console = self.enterprise_bom(), self.console_bom()
        merged = merge_enterprise_console(encoded(enterprise), encoded(console))
        self.assertEqual(set(merged['images']), ENTERPRISE_CONSOLE_SERVICES)
        self.bom_path.write_bytes(encoded(merged))
        result = self.run_export()
        self.assertEqual((result['images'], result['blobs'], len(self.requests)), (17, 3, 3))
        self.assertEqual(self.verify_bundle(), result)
        foreign = copy.deepcopy(console)
        foreign['source_sha'] = 'b'*40
        with self.assertRaises(ValueError):
            merge_enterprise_console(encoded(enterprise), encoded(foreign))
        foreign = copy.deepcopy(console)
        foreign['images']['worker']['config_digest'] = 'sha256:'+'b'*64
        with self.assertRaises(ValueError):
            merge_enterprise_console(encoded(enterprise), encoded(foreign))
        foreign = copy.deepcopy(console)
        del foreign['images']['grafana']
        with self.assertRaises(ValueError):
            merge_enterprise_console(encoded(enterprise), encoded(foreign))

    def test_full_enterprise_roundtrip_and_reject_mismatch(self):
        from oci_transport import BUSINESS_SERVICES, BUSINESS_PROFILE, FULL_ENTERPRISE_PROFILE, merge_full_enterprise
        from oci_envelope import pack, unpack
        technical=merge_enterprise_console(encoded(self.enterprise_bom()),encoded(self.console_bom()))
        business=dict(schema_version=1,classification=BUSINESS_PROFILE,source_sha=technical['source_sha'],
                      production_authorized=False,images={role:dict(self.bom['images']['worker'],
                        reference='127.0.0.1:15080/aiops-v3/'+role+'@'+self.md) for role in BUSINESS_SERVICES})
        self.assertEqual(len(read_bom(encoded(business))['images']),7)
        merged=merge_full_enterprise(encoded(technical),encoded(business))
        self.assertEqual(merged['classification'],FULL_ENTERPRISE_PROFILE)
        self.assertEqual(len(merged['images']),24)
        self.assertEqual(set(merged['images']),ENTERPRISE_CONSOLE_SERVICES|BUSINESS_SERVICES)
        self.bom_path.write_bytes(encoded(merged))
        result=self.run_export()
        self.assertEqual((result['images'],result['blobs'],len(self.requests)),(24,3,3))
        self.assertEqual(self.verify_bundle(),result)
        expected=digest(self.bom_path.read_bytes())
        archive=self.root/'full.tar'
        receipt=pack(self.bundle,archive,expected)
        restored=unpack(archive,self.root/'restored',receipt['archive_sha256'],expected)
        self.assertEqual(receipt,restored)
        self.assertEqual(restored['images'],24)
        for mutation in ('source','role','reference','scope','field'):
            foreign=copy.deepcopy(business)
            if mutation=='source': foreign['source_sha']='b'*40
            elif mutation=='role': del foreign['images']['n8n']
            elif mutation=='reference': foreign['images']['n8n']['reference']=foreign['images']['glpi']['reference']
            elif mutation=='scope': foreign['production_authorized']=True
            else: foreign['runtime_qualified']=True
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                merge_full_enterprise(encoded(technical),encoded(foreign))

    def test_enterprise_roundtrip(self):
        self.bom_path.write_bytes(encoded(self.enterprise_bom()))
        r = self.run_export()
        self.assertEqual((r['images'], r['blobs'], len(self.requests)), (13, 3, 3))
        self.assertEqual(self.verify_bundle(), r)
        self.assertEqual(set(read_bom(self.bom_path.read_bytes())['images']), ENTERPRISE_SERVICES)

    def test_enterprise_rejects_missing_foreign_or_downgraded_roles(self):
        for role in ('enterprise-owner', 'enterprise-browser', 'capacity-client'):
            b = self.enterprise_bom()
            del b['images'][role]
            with self.assertRaises(ValueError): read_bom(encoded(b))
        b = self.enterprise_bom()
        b['classification'] = 'DISPOSABLE_POC_E17_CAPACITY_IMAGE_BOM'
        with self.assertRaises(ValueError): read_bom(encoded(b))
        b = self.enterprise_bom()
        b['images']['foreign'] = b['images'].pop('enterprise-owner')
        with self.assertRaises(ValueError): read_bom(encoded(b))
        b = self.enterprise_bom()
        b['images']['enterprise-browser']['reference'] = b['images']['enterprise-owner']['reference']
        with self.assertRaises(ValueError): read_bom(encoded(b))

    def test_corrupted_download(self):
        self.store[self.ld] = b'wrong-content-bytes!!'
        with self.assertRaises(ValueError): self.run_export()
        self.assertFalse((self.bundle/'image-bom.json').exists())

    def test_missing_blob(self):
        del self.store[self.ld]
        with self.assertRaises(ValueError): self.run_export()

    def test_corrupted_archive(self):
        self.run_export(); (self.bundle/'blobs'/self.ld[7:]).write_bytes(b'x'*len(self.store[self.ld]))
        with self.assertRaises(ValueError): self.verify_bundle()

    def test_extra_blob(self):
        self.run_export(); (self.bundle/'blobs'/'unknown').write_bytes(b'x')
        with self.assertRaises(ValueError): self.verify_bundle()

    def test_symlink_blob(self):
        self.run_export(); p = self.bundle/'blobs'/self.ld[7:]; target = self.root/'outside'; p.rename(target); p.symlink_to(target)
        with self.assertRaises(ValueError): self.verify_bundle()

    def test_wrong_bom_digest(self):
        self.run_export()
        with self.assertRaises(ValueError): verify(self.bundle, 'sha256:'+'0'*64)

    def test_external_registry(self):
        self.bom['images']['gamma']['reference'] = 'example.invalid/gamma@'+self.md
        self.bom_path.write_bytes(encoded(self.bom))
        with self.assertRaises(ValueError): self.run_export()
        self.assertFalse(self.requests)

    def test_existing_destination(self):
        self.bundle.mkdir()
        with self.assertRaises(FileExistsError): self.run_export()
        self.assertFalse(self.requests)

    def test_foreign_layer_url(self):
        m = json.loads(self.store[self.md]); m['layers'][0]['urls'] = ['https://example.invalid/layer']
        new = encoded(m); md = digest(new); self.store[md] = new
        for s, row in self.bom['images'].items():
            row['manifest_digest'] = md; row['reference'] = '127.0.0.1:15080/aiops-v3/'+s+'@'+md
        self.bom_path.write_bytes(encoded(self.bom))
        with self.assertRaises(ValueError): self.run_export()
        self.assertFalse(any(self.ld in p for p in self.requests))


if __name__ == '__main__': unittest.main()
