"""Offline regression: synthetic signed eight-role archive, not runtime images."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from distribution_manifest import canonical, sha
from novashop_signed_distribution import FILES, statement, support_hashes
from oci_envelope import pack
from oci_transport import NOVASHOP_SERVICES, NOVASHOP_PROFILE
from novashop_demo_layout import prepare

SOURCE = "1" * 40
PRODUCER = "2" * 64


def fixture(root):
    bundle = root / "bundle"
    support = bundle / "support"
    support.mkdir(parents=True)
    store = root / "store"
    blobs = store / "blobs"
    blobs.mkdir(parents=True)

    def blob(raw):
        digest = sha(raw)
        (blobs / digest[7:]).write_bytes(raw)
        return digest

    images = {}
    for i, role in enumerate(sorted(NOVASHOP_SERVICES)):
        layer = bytes([i + 1])
        layer_sha = blob(layer)
        config = canonical({"os": "linux", "architecture": "amd64",
                            "rootfs": {"type": "layers", "diff_ids": [layer_sha]}})
        cfg = blob(config)
        docker = i % 2 == 0
        manifest = canonical({
            "schemaVersion": 2, "mediaType": ("application/vnd.docker.distribution.manifest.v2+json"
                                             if docker else "application/vnd.oci.image.manifest.v1+json"),
            "config": {"mediaType": ("application/vnd.docker.container.image.v1+json"
                                    if docker else "application/vnd.oci.image.config.v1+json"),
                       "digest": cfg, "size": len(config)},
            "layers": [{"mediaType": "application/vnd.oci.image.layer.v1.tar",
                        "digest": layer_sha, "size": len(layer)}]})
        man = blob(manifest)
        images[role] = {"manifest_digest": man, "config_digest": cfg,
                        "engine_image_id": cfg, "os": "linux", "architecture": "amd64",
                        "reference": "127.0.0.1:15080/aiops-v3/" + role + "@" + man}
    bom = canonical({"schema_version": 1, "classification": NOVASHOP_PROFILE,
                     "production_authorized": False, "source_sha": SOURCE,
                     "images": images})
    (store / "image-bom.json").write_bytes(bom)
    for name in FILES:
        path = support / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(bom if name == "image-bom.json" else
                         b"tasks.api tasks.api\n" if name == "prometheus.yml" else b"fixture\n")
    receipt = pack(store, bundle / "images.tar", sha(bom), novashop=True)
    # Bootstrap is authenticated by the original statement, never executed.
    (bundle / "registry.tar").write_bytes(b"fixture registry")
    doc = statement(SOURCE, PRODUCER, support_hashes(support),
                    receipt["archive_sha256"], sha(b"fixture registry"), sha(b"engine"))
    (bundle / "distribution.json").write_bytes(canonical(doc))
    key = root / "key.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(key)], check=True)
    subprocess.run(["openssl", "pkey", "-in", str(key), "-pubout", "-outform", "DER",
                    "-out", str(bundle / "public.der")], check=True)
    subprocess.run(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", str(key),
                    "-in", str(bundle / "distribution.json"), "-out",
                    str(bundle / "distribution.sig")], check=True)
    return bundle, sha((bundle / "public.der").read_bytes()), images


class LayoutTest(unittest.TestCase):
    def test_signed_fixture_and_rejections(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle, key, images = fixture(root)
            output = root / "out"
            with self.assertRaises(ValueError):
                prepare(bundle, output, SOURCE, PRODUCER, "sha256:" + "0"*64)
            self.assertFalse(output.exists())
            receipt = prepare(bundle, output, SOURCE, PRODUCER, key)
            self.assertEqual(len(receipt["images"]), 8)
            self.assertFalse(receipt["docker_imported"])
            self.assertFalse(receipt["production_authorized"])
            index = json.loads((output / "oci/index.json").read_bytes())
            self.assertEqual(sha((output / "oci/index.json").read_bytes()),
                             receipt["layout_index_sha256"])
            self.assertEqual(len(index["manifests"]), 8)
            for desc in index["manifests"]:
                role = desc["annotations"]["org.opencontainers.image.ref.name"]
                row = next(x for x in receipt["images"] if x["role"] == role)
                original = (output / "original-manifests" / (role + ".json")).read_bytes()
                self.assertEqual(sha(original), images[role]["manifest_digest"])
                self.assertEqual(desc["digest"], row["native_manifest_digest"])
                self.assertEqual(desc["mediaType"], "application/vnd.oci.image.manifest.v1+json")
                raw = (output / "oci/blobs/sha256" / desc["digest"][7:]).read_bytes()
                self.assertEqual(sha(raw), desc["digest"])
                self.assertEqual(len(raw), desc["size"])
                before, after = json.loads(original), json.loads(raw)
                for k in ("config",):
                    self.assertEqual(before[k]["digest"], after[k]["digest"])
                self.assertEqual([x["digest"] for x in before["layers"]],
                                 [x["digest"] for x in after["layers"]])
            self.assertEqual(sum(x["manifest_normalized"] for x in receipt["images"]), 4)
            marker = output / "marker"
            marker.write_text("preserve")
            with self.assertRaises(FileExistsError):
                prepare(bundle, output, SOURCE, PRODUCER, key)
            self.assertEqual(marker.read_text(), "preserve")
            with (bundle / "images.tar").open("ab") as f:
                f.write(b"altered")
            with self.assertRaises(ValueError):
                prepare(bundle, root / "tampered", SOURCE, PRODUCER, key)
            self.assertFalse((root / "tampered").exists())


if __name__ == "__main__":
    unittest.main()
