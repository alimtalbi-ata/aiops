"""Static packaging only; fabricated base BOM, no runtime evidence."""
import importlib
import json
from pathlib import Path
import tempfile
import unittest
from assemble import main as assemble_base,SERVICES

addon=importlib.import_module("assemble-console-addon")

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.base=self.root/"base"; self.out=self.root/"addon"; self.bom=self.root/"bom.json"
        self.bom.write_text(json.dumps({"classification":"DISPOSABLE_POC_IMAGE_BOM","source_sha":addon.SOURCE,
          "production_authorized":False,"images":{s:{"os":"linux","architecture":"amd64",
          "manifest_digest":"sha256:"+str(i)*64,"config_digest":"sha256:"+"a"*64,"engine_image_id":"sha256:"+"b"*64,
          "reference":"127.0.0.1:15080/aiops-v3/"+s+"@sha256:"+str(i)*64} for i,s in enumerate(SERVICES,1)}}))
        assemble_base(self.bom,self.base)
    def tearDown(self):
        self.temp.cleanup()
    def test_assemble(self):
        before=addon.files(self.base); m=addon.assemble(self.base,self.out)
        self.assertEqual(before,addon.files(self.base))
        self.assertEqual(m["files"],{k:v for k,v in addon.files(self.out).items() if k!="console-addon.json"})
        self.assertFalse(m["runtime_qualified"]); self.assertFalse(m["signed_distribution_qualified"])
        overlay=json.loads((self.out/"compose.consoles.yml").read_text())
        self.assertEqual(set(overlay["services"]),set(addon.IMAGES))
        for name,svc in overlay["services"].items():
            self.assertEqual(svc["image"],addon.IMAGES[name]); self.assertNotIn("build",svc)
            self.assertTrue(all(x.startswith("127.0.0.1:") for x in svc["ports"]))
            self.assertIn("ALL",svc["cap_drop"])
        self.assertTrue(overlay["networks"]["observability"]["internal"])
        self.assertNotIn("backend",overlay["services"]["grafana"]["networks"])
    def test_explicit_candidate(self):
        source="c"*40
        bom=json.loads(self.bom.read_text())
        bom["source_sha"]=source
        self.bom.write_text(json.dumps(bom))
        candidate=self.root/"candidate"
        assemble_base(self.bom,candidate,validate_v2=True)
        with self.assertRaises(ValueError):
            addon.assemble(candidate,self.out)
        with self.assertRaises(ValueError):
            addon.assemble(candidate,self.out,expected_source="d"*40)
        receipt=addon.assemble(candidate,self.out,expected_source=source)
        self.assertEqual(receipt["source_sha"],source)
        self.assertEqual(receipt["provenance"],{})
        self.assertFalse(receipt["runtime_qualified"])
        self.assertFalse(receipt["production_authorized"])
        self.assertFalse(receipt["signed_distribution_qualified"])
    def test_named_e17_schema(self):
        source="c"*40
        bom=json.loads(self.bom.read_text())
        bom["source_sha"]=source
        self.bom.write_text(json.dumps(bom))
        named=self.root/"named"
        assemble_base(self.bom,named,named_e17_schema=True)
        with self.assertRaises(ValueError):
            addon.assemble(named,self.out,expected_source=source)
        receipt=addon.assemble(named,self.out,expected_source=source,named_e17_schema=True)
        self.assertTrue(receipt["named_e17_schema"])
        self.assertFalse(receipt["signed_distribution_qualified"])
        self.assertFalse(receipt["runtime_qualified"])
        for name in ("010_e17_lab_ownership.sql","011_e17_lab_decision_grants.sql"):
            self.assertEqual((self.out/"sql"/name).read_bytes(),(named/"sql"/name).read_bytes())
            self.assertIn("./sql/"+name+":/docker-entrypoint-initdb.d/"+name+":ro",
                          (self.out/"compose.yml").read_text())
        # Recomputed manifest is not a license to substitute a migration.
        modified=named/"sql"/"010_e17_lab_ownership.sql"
        modified.write_text("-- foreign migration\n")
        mpath=named/"manifest.json"
        m=json.loads(mpath.read_text())
        m["files"]["sql/"+modified.name]=addon.digest(modified)
        mpath.write_text(json.dumps(m))
        with self.assertRaises(ValueError):
            addon.assemble(named,self.root/"tampered",expected_source=source,named_e17_schema=True)
    def test_tamper(self):
        (self.base/"compose.yml").write_text("services: {}\n")
        with self.assertRaises(ValueError):addon.assemble(self.base,self.out)
    def test_foreign_source(self):
        p=self.base/"manifest.json";m=json.loads(p.read_text());m["source_sha"]="a"*40;p.write_text(json.dumps(m))
        with self.assertRaises(ValueError):addon.assemble(self.base,self.out)
    def test_extra_file(self):
        (self.base/"secret.txt").write_text("test-only")
        with self.assertRaises(ValueError):addon.assemble(self.base,self.out)
    def test_symlink(self):
        (self.base/"bad").symlink_to(self.bom)
        with self.assertRaises(ValueError):addon.assemble(self.base,self.out)
    def test_existing_destination(self):
        self.out.mkdir()
        with self.assertRaises(ValueError):addon.assemble(self.base,self.out)

if __name__=="__main__":unittest.main()
