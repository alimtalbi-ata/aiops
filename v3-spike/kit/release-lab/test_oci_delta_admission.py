import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from distribution_manifest import sha
from oci_delta_admission import admit


class AdmissionTests(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)

        self.base = b"base-bom"
        self.partial = b"partial-bom"
        self.archive = b"archive"

        for name, data in (
            ("base", self.base),
            ("partial", self.partial),
            ("archive", self.archive),
        ):
            (root / name).write_bytes(data)

        self.args = dict(
            base_manifest=root / "base-manifest",
            base_signature=root / "base-signature",
            base_public=root / "base-public",
            base_trust=sha(b"base-key"),
            base_source="a"*40,
            base_daemon="test-daemon",
            expected_base_sha=sha(self.base),
            delta_manifest=root / "delta-manifest",
            delta_signature=root / "delta-signature",
            delta_public=root / "delta-public",
            delta_trust=sha(b"delta-key"),
            target_source="b"*40,
            base_bom=root / "base",
            partial_bom=root / "partial",
            archive=root / "archive",
            base_store=root,
        )

        self.base_auth = {
            "statement": {
                "bom_sha256": sha(self.base),
            },
            "statement_sha256": sha(b"base-statement"),
            "public_key_sha256": self.args["base_trust"],
        }

        self.delta_auth = {
            "statement": {
                "base_source_sha": "a"*40,
                "delta_archive_sha256": sha(self.archive),
                "replaced_roles": ["enterprise-browser"],
            },
            "statement_sha256": sha(b"delta-statement"),
            "public_key_sha256": self.args["delta_trust"],
        }

        self.content = {
            "content_verified": True,
            "replaced_roles": ["enterprise-browser"],
        }

        for name, value in (
            ("verify_base", self.base_auth),
            ("verify_delta", self.delta_auth),
            ("verify_content", self.content),
        ):
            p = patch(
                "oci_delta_admission." + name,
                return_value=value,
            )
            setattr(self, name, p.start())
            self.addCleanup(p.stop)

    def test_valid(self):
        result = admit(**self.args)
        self.assertTrue(result["base_bom_authenticated"])
        self.assertTrue(result["signature_verified"])
        self.assertTrue(result["content_verified"])

    def test_no_authority(self):
        result = admit(**self.args)

        for field in (
            "qualification_verified",
            "qualification_inherited",
            "installation_authorized",
            "activated",
            "production_authorized",
            "base_distribution_fully_verified",
        ):
            self.assertIs(result[field], False)

    def test_base_signature_failure(self):
        self.verify_base.side_effect = ValueError("signature")

        with self.assertRaises(ValueError):
            admit(**self.args)

        self.verify_delta.assert_not_called()
        self.verify_content.assert_not_called()

    def test_wrong_base_bom(self):
        self.base_auth["statement"]["bom_sha256"] = sha(b"wrong")

        with self.assertRaises(ValueError):
            admit(**self.args)

        self.verify_delta.assert_not_called()

    def test_delta_signature_failure(self):
        self.verify_delta.side_effect = ValueError("signature")

        with self.assertRaises(ValueError):
            admit(**self.args)

        self.verify_content.assert_not_called()

    def test_wrong_source(self):
        self.delta_auth["statement"]["base_source_sha"] = "c"*40

        with self.assertRaises(ValueError):
            admit(**self.args)

        self.verify_content.assert_not_called()

    def test_content_failure(self):
        self.verify_content.side_effect = ValueError("content")

        with self.assertRaises(ValueError):
            admit(**self.args)

    def test_wrong_replacement_scope(self):
        self.content["replaced_roles"] = ["core"]

        with self.assertRaises(ValueError):
            admit(**self.args)

    def test_private_snapshot(self):
        def check(*args):
            self.assertEqual(args[4].read_bytes(), self.base)
            self.assertEqual(args[5].read_bytes(), self.partial)
            self.assertEqual(args[6].read_bytes(), self.archive)

            self.args["archive"].write_bytes(b"substitution")
            return self.delta_auth

        self.verify_delta.side_effect = check

        admit(**self.args)

        self.verify_content.assert_called_once_with(
            self.base,
            self.partial,
            self.archive,
            sha(self.archive),
            self.args["base_store"],
        )


if __name__ == "__main__":
    unittest.main()
