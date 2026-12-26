"""Synthetic OCI layers only. Never run, pull or unpack the Owner image."""
import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kit" / "release-lab"))
import verify_enterprise_owner_files as owner
from oci_transport import FULL_ENTERPRISE_SERVICES, digest


class OwnerFileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.store = self.root / "blobs"
        self.store.mkdir()
        self.items = {name: name.encode() for name in owner.FILES}
        self.items["lab/source-sha"] = (owner.SOURCE + "\n").encode()
        self.key = "lab/qa/enterprise_proxy_campaign_diagnostics.py"
        self.pins = {k: digest(v) for k, v in self.items.items()}

    def layer(self, rows):
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w:gz") as archive:
            for name, value in rows:
                entry = tarfile.TarInfo(name)
                if value is None:
                    entry.type = tarfile.SYMTYPE
                    entry.linkname = "elsewhere"
                else:
                    entry.size = len(value)
                archive.addfile(entry, io.BytesIO(value or b""))
        raw = out.getvalue()
        blob = digest(raw)
        (self.store / blob[7:]).write_bytes(raw)
        return {"mediaType": "application/vnd.oci.image.layer.v1.tar+gzip",
                "size": len(raw), "digest": blob}

    def fixture(self, *layers):
        manifest = json.dumps({"schemaVersion": 2, "layers": layers,
                               "mediaType": "application/vnd.oci.image.manifest.v1+json"}).encode()
        ref = digest(manifest)
        (self.store / ref[7:]).write_bytes(manifest)
        images = {name: dict(manifest_digest=ref, config_digest=ref, engine_image_id=ref,
                             reference=f"127.0.0.1:15080/aiops-v3/{name}@{ref}",
                             os="linux", architecture="amd64") for name in FULL_ENTERPRISE_SERVICES}
        bom = json.dumps(dict(images=images, schema_version=1, production_authorized=False,
                              source_sha=owner.SOURCE, classification=owner.FULL_ENTERPRISE_PROFILE)).encode()
        (self.root / "image-bom.json").write_bytes(bom)
        return patch.multiple(owner, BOM=digest(bom), FILES=self.pins)

    def test_exact_split_and_no_extraction(self):
        rows = list(self.items.items())
        layers = [self.layer(rows[:2]), self.layer(rows[2:])]
        with self.fixture(*layers):
            proof = owner.verify(self.root)
        with self.assertRaisesRegex(ValueError, "foreign OCI document"):
            owner.verify(self.root)  # real pin must reject a synthetic BOM
        self.assertEqual(set(proof["files"]), set(self.items))
        self.assertEqual(proof["files"][self.key]["layer"], layers[0]["digest"])
        self.assertFalse(proof["runtime_qualified"] or proof["production_authorized"])
        self.assertFalse((self.root / "lab").exists())

    def test_later_mask_or_replacement(self):
        for name, data in [("lab/qa/.wh.enterprise_proxy_campaign_diagnostics.py", b""),
                           ("lab/.wh.qa", b""), ("lab/qa/.wh..wh..opq", b""),
                           (".wh.lab", b""), ("lab/qa", None), ("../lab", b"x"),
                           ("./" + self.key, self.items[self.key])]:
            with self.subTest(name=name), self.fixture(self.layer(self.items.items()),
                                                      self.layer([(name, data)])):
                with self.assertRaises(ValueError):
                    owner.verify(self.root)

    def test_missing_corrupt_or_indirect_file(self):
        for key in self.items:
            for data in (None, b"wrong", b""):
                changed = dict(self.items)
                if data == b"":
                    del changed[key]
                else:
                    changed[key] = data
                with self.subTest(key=key, data=data), self.fixture(self.layer(changed.items())):
                    with self.assertRaises(ValueError):
                        owner.verify(self.root)

    def test_bad_layer_or_symlink(self):
        layer = self.layer(self.items.items())
        path = self.store / layer["digest"][7:]
        with self.fixture(layer):
            path.write_bytes(b"x" * layer["size"])
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                owner.verify(self.root)
            path.unlink()
            path.symlink_to(self.root / "image-bom.json")
            with self.assertRaisesRegex(ValueError, "unsafe Owner layer"):
                owner.verify(self.root)
