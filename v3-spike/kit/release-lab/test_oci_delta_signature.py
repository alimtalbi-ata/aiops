import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from distribution_manifest import canonical, sha
from oci_delta_signature import create, verify
from oci_partial import PARTIAL_PROFILE
from test_oci_update_plan import (
    inventory, raw, replace_image,
)


class DeltaSignatureTests(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

        self.base = self.root / "base.json"
        self.partial = self.root / "partial.json"
        self.archive = self.root / "delta.tar.gz"
        self.manifest = self.root / "manifest.json"
        self.sig = self.root / "manifest.sig"
        self.private = self.root / "private.pem"
        self.public = self.root / "public.der"

        base = inventory()
        candidate = json.loads(raw(base))

        replace_image(candidate, "enterprise-browser", 900)

        self.base.write_bytes(raw(base))
        self.base_sha = sha(self.base.read_bytes())
        self.target = "b" * 40

        self.partial.write_bytes(canonical({
            "schema_version": 1,
            "classification": PARTIAL_PROFILE,
            "base_bom_sha256": self.base_sha,
            "source_sha": self.target,
            "images": {
                "enterprise-browser":
                    candidate["images"]["enterprise-browser"],
            },
            "production_authorized": False,
        }))

        # Signature tests authenticate bytes only.
        # Archive structure is verified separately.
        self.archive.write_bytes(b"synthetic-delta-content")

        self.openssl(
            "genpkey", "-algorithm", "ED25519",
            "-out", self.private,
        )

        self.openssl(
            "pkey", "-in", self.private,
            "-pubout", "-outform", "DER",
            "-out", self.public,
        )

        self.trust = sha(self.public.read_bytes())

        create(
            self.manifest,
            self.base,
            self.partial,
            self.archive,
        )

        self.sign()

    def openssl(self, *args):
        subprocess.run(
            ["openssl", *map(str, args)],
            check=True,
            timeout=15,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def sign(self):
        self.openssl(
            "pkeyutl", "-sign", "-rawin",
            "-inkey", self.private,
            "-in", self.manifest,
            "-out", self.sig,
        )

    def check(self, **overrides):
        args = {
            "path": self.manifest,
            "signature": self.sig,
            "public_key": self.public,
            "expected_key_sha": self.trust,
            "base": self.base,
            "partial": self.partial,
            "archive": self.archive,
            "expected_base_sha": self.base_sha,
            "expected_target_source": self.target,
        }
        args.update(overrides)
        return verify(**args)

    def test_valid(self):
        r = self.check()
        self.assertTrue(r["signature_verified"])
        self.assertEqual(
            r["statement"]["replaced_roles"],
            ["enterprise-browser"],
        )

    def test_no_authority(self):
        r = self.check()
        for field in (
            "base_signature_verified",
            "content_verified",
            "qualification_verified",
            "installation_authorized",
            "activated",
            "production_authorized",
        ):
            self.assertIs(r[field], False)

    def test_wrong_trust(self):
        with self.assertRaises(ValueError):
            self.check(expected_key_sha="sha256:" + "0"*64)

    def test_wrong_base(self):
        with self.assertRaises(ValueError):
            self.check(expected_base_sha="sha256:" + "0"*64)

    def test_wrong_target(self):
        with self.assertRaises(ValueError):
            self.check(expected_target_source="c"*40)

    def test_tampered_archive(self):
        self.archive.write_bytes(b"modified")
        with self.assertRaises(ValueError):
            self.check()

    def test_tampered_partial(self):
        self.partial.write_bytes(
            self.partial.read_bytes() + b" "
        )
        with self.assertRaises(ValueError):
            self.check()

    def test_tampered_signature(self):
        sig = self.sig.read_bytes()
        self.sig.write_bytes(
            bytes([sig[0] ^ 1]) + sig[1:]
        )
        with self.assertRaises(ValueError):
            self.check()

    def test_truncated_signature(self):
        self.sig.write_bytes(
            self.sig.read_bytes()[:-1]
        )
        with self.assertRaises(ValueError):
            self.check()

    def test_signed_production_authority_refused(self):
        doc = json.loads(self.manifest.read_bytes())
        doc["production_authorized"] = True
        self.manifest.write_bytes(canonical(doc))
        self.sign()
        with self.assertRaises(ValueError):
            self.check()

    def test_signed_installation_authority_refused(self):
        doc = json.loads(self.manifest.read_bytes())
        doc["installation_authorized"] = True
        self.manifest.write_bytes(canonical(doc))
        self.sign()
        with self.assertRaises(ValueError):
            self.check()

    def test_signed_extra_field_refused(self):
        doc = json.loads(self.manifest.read_bytes())
        doc["unexpected"] = True
        self.manifest.write_bytes(canonical(doc))
        self.sign()
        with self.assertRaises(ValueError):
            self.check()

    def test_signed_duplicate_field_refused(self):
        original = self.manifest.read_bytes()
        self.manifest.write_bytes(
            b'{"schema_version":1,' + original[1:]
        )
        self.sign()
        with self.assertRaises(ValueError):
            self.check()

    def test_exclusive_create(self):
        with self.assertRaises(FileExistsError):
            create(
                self.manifest,
                self.base,
                self.partial,
                self.archive,
            )


if __name__ == "__main__":
    unittest.main()
