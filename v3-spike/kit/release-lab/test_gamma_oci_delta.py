"""Synthetic signed 24-role delta: exactly GAMMA changes, never activate."""
import io
import json
import tarfile
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from oci_transport import FULL_ENTERPRISE_PROFILE, FULL_ENTERPRISE_SERVICES, SERVICES, digest, verify
from oci_update_plan import plan
from oci_delta_pack import pack_delta
from oci_delta_unpack import reconstruct, reconstruct_signed
from oci_delta_signature import create


def raw(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


class GammaDeltaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.old = self.root / "baseline"
        self.new = self.root / "target"
        self.dest = self.root / "receiver"
        self.old.mkdir()
        (self.old / "blobs").mkdir()
        cfg = raw({"os": "linux", "architecture": "amd64"})

        def blob(root, data):
            d = digest(data)
            (root / "blobs" / d[7:]).write_bytes(data)
            return d

        def image(root, layer):
            c, l = blob(root, cfg), blob(root, layer)
            m = blob(root, raw({
                "schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "config": {"mediaType": "application/vnd.oci.image.config.v1+json",
                           "digest": c, "size": len(cfg)},
                "layers": [{"mediaType": "application/vnd.oci.image.layer.v1.tar+gzip",
                            "digest": l, "size": len(layer)}]}))
            return {"manifest_digest": m, "config_digest": c, "engine_image_id": c,
                    "os": "linux", "architecture": "amd64"}

        def role_row(role, image):
            return {**image, "reference": "127.0.0.1:15080/aiops-v3/" + role + "@" + image["manifest_digest"]}

        shared = image(self.old, b"synthetic baseline layer")
        before = {"schema_version": 1, "classification": FULL_ENTERPRISE_PROFILE, "source_sha": "a"*40,
                  "production_authorized": False,
                  "images": {role: role_row(role, shared) for role in FULL_ENTERPRISE_SERVICES}}
        (self.old / "image-bom.json").write_bytes(raw(before))
        shutil.copytree(self.old, self.new)
        after = json.loads(raw(before))
        after["source_sha"] = "b"*40
        after["images"]["gamma"] = role_row("gamma", image(self.new, b"synthetic GAMMA update layer"))
        (self.new / "image-bom.json").write_bytes(raw(after))
        self.old_sha, self.new_sha = digest(raw(before)), digest(raw(after))
        self.archive = self.root / "delta.tar"
        self.delta = pack_delta(self.old, self.new, self.archive, self.old_sha, self.new_sha)
        self.statement = self.root / "statement.json"
        self.signature = self.root / "statement.sig"
        self.private = self.root / "private.pem"
        self.public = self.root / "public.der"
        self.openssl("genpkey", "-algorithm", "ED25519", "-out", self.private)
        self.openssl("pkey", "-in", self.private, "-pubout", "-outform", "DER", "-out", self.public)
        self.keysha = digest(self.public.read_bytes())
        self.pins = ("b"*40, "d"*64, self.old_sha, self.new_sha,
                     self.delta["archive_sha256"], self.delta["delta_sha256"],
                     digest(b"synthetic target support statement pin"))
        create(self.statement, *self.pins)
        self.openssl("pkeyutl", "-sign", "-rawin", "-inkey", self.private,
                     "-in", self.statement, "-out", self.signature)

    def openssl(self, *args):
        subprocess.run(["openssl", *map(str, args)], check=True, capture_output=True, timeout=15)

    def receive(self, keysha=None, pins=None):
        return reconstruct_signed(self.old, self.archive, self.dest, self.statement,
                                  self.signature, self.public, keysha or self.keysha,
                                  *(pins or self.pins))

    def test_signed_gamma_only_roundtrip(self):
        changes = plan((self.old / "image-bom.json").read_bytes(),
                       (self.new / "image-bom.json").read_bytes(), self.old_sha, self.new_sha)
        self.assertEqual(changes["changed_images"], ["gamma"])
        self.assertEqual(changes["unchanged_image_count"], 23)
        receipt = self.receive()
        self.assertEqual(receipt["images"], 24)
        self.assertTrue(receipt["signature_verified"])
        self.assertFalse(receipt["target_support_admitted"])
        self.assertFalse(receipt["activated"])
        self.assertFalse(receipt["production_authorized"])
        self.assertEqual(verify(self.old, self.old_sha)["images"], 24)
        self.assertEqual(verify(self.dest, self.new_sha), verify(self.new, self.new_sha))

    def test_cli_stale_baseline_then_retry(self):
        # The receiver already has a different valid BOM than the one requested.
        self.old, self.new = self.new, self.old
        self.assert_cli_refused(self.pins, "BOM digest mismatch")
        self.old, self.new = self.new, self.old
        result = self.cli(self.pins)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(verify(self.dest, self.new_sha), verify(self.new, self.new_sha))

    def test_cli_reverse_delta_restores_exact_baseline(self):
        self.receive()
        # Use the actual reconstructed tree as the source for the reverse delta.
        self.old, self.new, self.dest = self.dest, self.old, self.root / "restored"
        self.archive = self.root / "reverse.tar"
        delta = pack_delta(self.old, self.new, self.archive, self.new_sha, self.old_sha)
        pins = ("a"*40, self.pins[1], self.new_sha, self.old_sha,
                delta["archive_sha256"], delta["delta_sha256"],
                digest(b"synthetic baseline support statement pin"))
        result = self.cli(pins)
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["images"], 24)
        self.assertTrue(receipt["signature_verified"])
        for flag in ("activated", "target_support_admitted", "production_authorized"):
            self.assertIs(receipt[flag], False)
        self.assertEqual(verify(self.dest, self.old_sha), verify(self.new, self.old_sha))
        def files(root):
            return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
        self.assertEqual(files(self.dest), files(self.new))

    def test_untrusted_key_rejected(self):
        with self.assertRaises(ValueError):
            self.receive(keysha=digest(b"foreign key"))
        self.assertFalse(self.dest.exists())

    def test_wrong_target_statement_pin_rejected(self):
        with self.assertRaises(ValueError):
            self.receive(pins=(*self.pins[:-1], digest(b"foreign statement")))
        self.assertFalse(self.dest.exists())

    def test_archive_tamper_rejected(self):
        with self.archive.open("ab") as out:
            out.write(b"tamper")
        with self.assertRaises(ValueError):
            self.receive()
        self.assertFalse(self.dest.exists())

    def test_existing_destination_preserved(self):
        self.dest.mkdir()
        marker = self.dest / "keep"
        marker.write_text("unchanged")
        with self.assertRaises(ValueError):
            self.receive()
        self.assertEqual(marker.read_text(), "unchanged")

    def cli(self, pins):
        self.statement.unlink()
        self.signature.unlink()
        create(self.statement, *pins)
        self.openssl("pkeyutl", "-sign", "-rawin", "-inkey", self.private,
                     "-in", self.statement, "-out", self.signature)
        snapshots = lambda root: {str(p.relative_to(root)): digest(p.read_bytes())
                                  for p in root.rglob("*") if p.is_file()}
        before = snapshots(self.old), snapshots(self.new)
        result = subprocess.run(
            ["bash", str(Path(__file__).with_name("aiops")), "delta-reconstruct",
             *map(str, (self.old, self.archive, self.dest, self.statement,
                        self.signature, self.public, self.keysha, *pins))],
            capture_output=True, text=True, timeout=20)
        self.assertEqual(before, (snapshots(self.old), snapshots(self.new)))
        return result

    def assert_cli_refused(self, pins, reason):
        result = self.cli(pins)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(reason, result.stderr)
        self.assertFalse(self.dest.exists())
        self.assertFalse(list(self.root.glob(".delta-stage-*")))

    def test_cli_valid_signed_full_roundtrip(self):
        result = self.cli(self.pins)
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["source_sha"], self.pins[0])
        self.assertEqual(receipt["images"], 24)
        self.assertTrue(receipt["signature_verified"])
        for flag in ("activated", "target_support_admitted", "production_authorized"):
            self.assertIs(receipt[flag], False)
        self.assertEqual(verify(self.dest, self.new_sha), verify(self.new, self.new_sha))

    def test_cli_signed_source_mismatch(self):
        self.assert_cli_refused(("c"*40, *self.pins[1:]), "target source mismatch")

    def rewrite_inventory(self, transform):
        archive = self.root / "rewritten.tar"
        with tarfile.open(self.archive, "r:") as src, tarfile.open(archive, "w:") as dst:
            for member in src:
                data = src.extractfile(member).read()
                if member.name == "delta.json":
                    data = transform(data)
                    member.size = len(data)
                    delta_sha = digest(data)
                dst.addfile(member, io.BytesIO(data))
        self.archive = archive
        return (*self.pins[:4], digest(archive.read_bytes()), delta_sha, self.pins[-1])

    def test_cli_signed_duplicate_inventory_key(self):
        def duplicate(data):
            parsed = json.loads(data)
            self.assertIs(parsed["production_authorized"], False)
            return b'{"production_authorized":true,' + data[1:]
        self.assert_cli_refused(self.rewrite_inventory(duplicate), "duplicate JSON key")

    def test_cli_signed_foreign_reuse(self):
        def foreign(data):
            parsed = json.loads(data)
            parsed["reused_blobs"].append(digest(b"not present in baseline"))
            return raw(parsed)
        result = self.cli(self.rewrite_inventory(foreign))
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertFalse(self.dest.exists())

    def reduced_profile(self):
        for root in (self.old, self.new):
            path = root / "image-bom.json"
            bom = json.loads(path.read_bytes())
            bom["classification"] = "DISPOSABLE_POC_E17_IMAGE_BOM"
            bom["images"] = {role: row for role, row in bom["images"].items()
                             if role in SERVICES}
            path.write_bytes(raw(bom))
        self.old_sha = digest((self.old / "image-bom.json").read_bytes())
        self.new_sha = digest((self.new / "image-bom.json").read_bytes())
        self.archive = self.root / "reduced.tar"
        delta = pack_delta(self.old, self.new, self.archive, self.old_sha, self.new_sha)
        return (*self.pins[:2], self.old_sha, self.new_sha,
                delta["archive_sha256"], delta["delta_sha256"], self.pins[-1])

    def test_cli_signed_reduced_profile(self):
        self.assert_cli_refused(self.reduced_profile(), "signed delta requires FULL Enterprise")

    def test_unsigned_legacy_reduced_profile(self):
        pins = self.reduced_profile()
        receipt = reconstruct(self.old, self.archive, self.dest,
                              self.old_sha, self.new_sha, pins[4])
        self.assertEqual(receipt["images"], len(SERVICES))
        self.assertIs(receipt["signature_verified"], False)
        self.assertIs(receipt["activated"], False)
        self.assertIs(receipt["production_authorized"], False)
