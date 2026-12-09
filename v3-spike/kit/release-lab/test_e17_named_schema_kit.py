"""Candidate-only schema packaging; no Docker, signature or runtime claim."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import assemble
import runtime_payload as support
from product_topology_compose import validate

SOURCE = "a"*40

class NamedSchemaKit(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.images={s:{"os":"linux","architecture":"amd64",
            "reference":"127.0.0.1:15080/aiops-v3/"+s+"@sha256:"+"b"*64,
            **{k:"sha256:"+"b"*64 for k in ("manifest_digest","config_digest","engine_image_id")}}
            for s in assemble.SERVICES}
        self.bom=self.root/"bom.json"
        self.bom.write_text(json.dumps({"classification":"DISPOSABLE_POC_IMAGE_BOM",
            "source_sha":SOURCE,"production_authorized":False,"images":self.images}))

    def test_explicit_assembly_and_legacy_unchanged(self):
        legacy=self.root/"legacy"
        named=self.root/"named"
        assemble.main(self.bom,legacy,validate_v2=True)
        assemble.main(self.bom,named,named_e17_schema=True)
        old=json.loads((legacy/"manifest.json").read_text())
        new=json.loads((named/"manifest.json").read_text())
        self.assertEqual(set(new["files"])-set(old["files"]),{"sql/"+n for n in assemble.NAMED_SQL})
        for n in assemble.NAMED_SQL:
            f=named/"sql"/n
            self.assertEqual(f.read_bytes(),(assemble.REPO/"db"/"migrations"/n).read_bytes())
            self.assertEqual(new["files"]["sql/"+n],hashlib.sha256(f.read_bytes()).hexdigest())
            self.assertEqual(f.stat().st_mode & 0o777,0o644)
        text=(named/"compose.yml").read_text()
        with self.assertRaises(ValueError): validate(text,self.images)
        with self.assertRaises(ValueError): validate(text.replace("011_e17_lab_decision_grants.sql:ro","011_e17_lab_decision_grants.sql:rw"),self.images,named_e17_schema=True)
        validate(text,self.images,named_e17_schema=True)

    def test_support_inventory_explicit_and_digest_bound(self):
        dest=self.root/"support"
        receipt=support.stage(assemble.REPO,dest,SOURCE,named_e17_schema=True)
        self.assertEqual(support.verify(dest,receipt["manifest_sha256"],SOURCE,named_e17_schema=True),receipt)
        with self.assertRaises(ValueError): support.verify(dest,receipt["manifest_sha256"],SOURCE)
        path=dest/"db/migrations/011_e17_lab_decision_grants.sql"
        path.write_text("changed")
        with self.assertRaises(ValueError): support.verify(dest,receipt["manifest_sha256"],SOURCE,named_e17_schema=True)
