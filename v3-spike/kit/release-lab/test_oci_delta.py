import tempfile
import unittest
from pathlib import Path

from oci_delta import delta_plan
from oci_transport import digest
from oci_partial import PARTIAL_PROFILE
from test_oci_update_plan import inventory, raw


class DeltaTests(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        self.base_store = Path(tmp.name) / "base"
        self.new_store = Path(tmp.name) / "candidate"

        self.base_store.mkdir()
        self.new_store.mkdir()

        self.base = inventory()

        self.config = raw({
            "os": "linux",
            "architecture": "amd64",
        })

        self.common = b"shared OCI layer"
        self.new_layer = b"new browser correction"

        old = self.image(
            self.base_store, [self.common]
        )

        for role in self.base["images"]:
            self.base["images"][role] = self.row(
                role, old
            )

        new = self.image(
            self.new_store,
            [self.common, self.new_layer],
        )

        self.partial = {
            "schema_version": 1,
            "classification": PARTIAL_PROFILE,
            "base_bom_sha256": digest(raw(self.base)),
            "source_sha": "b" * 40,
            "images": {
                "enterprise-browser": self.row(
                    "enterprise-browser", new
                )
            },
            "production_authorized": False,
        }

        # Simulate a delivery containing only new blobs.
        for data in (self.config, self.common):
            (self.new_store / digest(data)[7:]).unlink()

    def put(self, store, data):
        d = digest(data)
        (store / d[7:]).write_bytes(data)
        return d

    def image(self, store, layers):
        cfg = self.put(store, self.config)

        descriptors = [
            {
                "mediaType":
                    "application/vnd.oci.image.layer.v1.tar+gzip",
                "digest": self.put(store, layer),
                "size": len(layer),
            }
            for layer in layers
        ]

        manifest = raw({
            "schemaVersion": 2,
            "mediaType":
                "application/vnd.oci.image.manifest.v1+json",
            "config": {
                "mediaType":
                    "application/vnd.oci.image.config.v1+json",
                "digest": cfg,
                "size": len(self.config),
            },
            "layers": descriptors,
        })

        return self.put(store, manifest), cfg

    def row(self, role, image):
        manifest, config = image

        return {
            "manifest_digest": manifest,
            "config_digest": config,
            "engine_image_id": config,
            "reference": (
                "127.0.0.1:15080/aiops-v3/"
                + role + "@" + manifest
            ),
            "os": "linux",
            "architecture": "amd64",
        }

    def plan(self):
        return delta_plan(
            raw(self.base),
            raw(self.partial),
            self.base_store,
            self.new_store,
        )

    def test_only_new_blobs_transferred(self):
        r = self.plan()
        self.assertEqual(r["transfer_blob_count"], 2)
        self.assertEqual(r["reused_blob_count"], 3)
        self.assertEqual(r["target_blob_count"], 5)

    def test_shared_layer_not_transferred(self):
        r = self.plan()
        self.assertIn(
            digest(self.common), r["reused_blobs"]
        )
        self.assertNotIn(
            digest(self.common), r["transfer_blobs"]
        )

    def test_exact_transfer_bytes(self):
        r = self.plan()
        expected = sum(
            p.stat().st_size
            for p in self.new_store.iterdir()
        )
        self.assertEqual(r["transfer_bytes"], expected)

    def test_missing_blob_refused(self):
        (self.new_store /
         digest(self.new_layer)[7:]).unlink()

        with self.assertRaises(ValueError):
            self.plan()

    def test_corrupted_new_blob_refused(self):
        (self.new_store /
         digest(self.new_layer)[7:]).write_bytes(
            b"x" * len(self.new_layer)
        )

        with self.assertRaises(ValueError):
            self.plan()

    def test_corrupted_base_refused(self):
        (self.base_store /
         digest(self.common)[7:]).write_bytes(
            b"x" * len(self.common)
        )

        with self.assertRaises(ValueError):
            self.plan()

    def test_symlink_refused(self):
        path = self.new_store / digest(self.new_layer)[7:]
        path.unlink()
        path.symlink_to(
            self.base_store / digest(self.common)[7:]
        )

        with self.assertRaises((ValueError, OSError)):
            self.plan()

    def test_deterministic(self):
        self.assertEqual(self.plan(), self.plan())

    def test_no_automatic_authority(self):
        r = self.plan()
        self.assertTrue(r["content_verified"])

        for field in (
            "signature_verified",
            "qualification_verified",
            "installation_authorized",
            "activated",
            "production_authorized",
        ):
            self.assertFalse(r[field])


if __name__ == "__main__":
    unittest.main()
