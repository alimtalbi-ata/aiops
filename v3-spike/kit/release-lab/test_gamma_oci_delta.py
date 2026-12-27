"""Synthetic signed 24-role delta: exactly GAMMA changes, never activate."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from oci_transport import FULL_ENTERPRISE_PROFILE, FULL_ENTERPRISE_SERVICES, digest, verify
from oci_update_plan import plan
from oci_delta_pack import pack_delta
from oci_delta_unpack import reconstruct_signed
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
