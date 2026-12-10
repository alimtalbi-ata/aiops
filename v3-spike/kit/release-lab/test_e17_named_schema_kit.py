"""Candidate-only schema packaging; no Docker, signature or runtime claim."""
import hashlib
import json
from pathlib import Path
import tempfile
import subprocess
import sys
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
        read_sql = "012_e17_lab_read_grants.sql"
        self.assertIn("sql/"+read_sql,new["files"])
        self.assertNotIn("sql/"+read_sql,old["files"])
        for n in assemble.NAMED_SQL:
            f=named/"sql"/n
            self.assertEqual(f.read_bytes(),(assemble.REPO/"db"/"migrations"/n).read_bytes())
            self.assertEqual(new["files"]["sql/"+n],hashlib.sha256(f.read_bytes()).hexdigest())
            self.assertEqual(f.stat().st_mode & 0o777,0o644)
        text=(named/"compose.yml").read_text()
        with self.assertRaises(ValueError): validate(text,self.images)
        with self.assertRaises(ValueError): validate(text.replace("011_e17_lab_decision_grants.sql:ro","011_e17_lab_decision_grants.sql:rw"),self.images,named_e17_schema=True)
        mount = "      - ./sql/"+read_sql+":/docker-entrypoint-initdb.d/"+read_sql+":ro\n"
        self.assertEqual(text.count(mount),1)
        with self.assertRaises(ValueError):
            validate(text.replace(mount,""),self.images,named_e17_schema=True)
        with self.assertRaises(ValueError):
            validate(text.replace(mount,mount.replace(":ro",":rw")),self.images,named_e17_schema=True)
        validate(text,self.images,named_e17_schema=True)

    def test_support_inventory_explicit_and_digest_bound(self):
        dest=self.root/"support"
        receipt=support.stage(assemble.REPO,dest,SOURCE,named_e17_schema=True)
        self.assertEqual(support.verify(dest,receipt["manifest_sha256"],SOURCE,named_e17_schema=True),receipt)
        with self.assertRaises(ValueError): support.verify(dest,receipt["manifest_sha256"],SOURCE)
        # Execute the existing assembler from the verified export itself,
        # not from the source checkout. No image build or runtime startup.
        bundle=self.root/"from-support"
        subprocess.run([sys.executable,"-B",str(dest/support.LAB/"assemble.py"),
                        str(self.bom),str(bundle),"--named-e17-schema"],
                       cwd=self.root,check=True)
        manifest=json.loads((bundle/"manifest.json").read_text())
        for name in assemble.NAMED_SQL:
            source=dest/"db/migrations"/name
            packaged=bundle/"sql"/name
            self.assertEqual(source.read_bytes(),packaged.read_bytes())
            self.assertEqual(manifest["files"]["sql/"+name],
                             hashlib.sha256(source.read_bytes()).hexdigest())
        self.assertEqual(support.verify(dest,receipt["manifest_sha256"],SOURCE,named_e17_schema=True),receipt)
        for name in ("011_e17_lab_decision_grants.sql","012_e17_lab_read_grants.sql"):
            path=dest/"db/migrations"/name
            exact=path.read_bytes()
            try:
                path.write_bytes(exact+b"\n-- changed\n")
                with self.assertRaises(ValueError):
                    support.verify(dest,receipt["manifest_sha256"],SOURCE,named_e17_schema=True)
            finally:
                path.write_bytes(exact)
