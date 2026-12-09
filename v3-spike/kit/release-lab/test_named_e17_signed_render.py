"""Static closure tests; no signature or runtime PASS claimed by these fixtures."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from assemble import main as assemble, SERVICES
from named_e17_signed_render import project_base
from runtime_payload import sha

class Tests(unittest.TestCase):
    def test_exact_signed_base_projection(self):
        with TemporaryDirectory() as temp:
            root=Path(temp).resolve()
            source="c"*40
            bom={"classification":"DISPOSABLE_POC_IMAGE_BOM","source_sha":source,
                 "production_authorized":False,"images":{}}
            for i,name in enumerate(SERVICES,1):
                digest="sha256:"+str(i)*64
                bom["images"][name]={"reference":"127.0.0.1:15080/aiops-v3/"+name+"@"+digest,
                    "manifest_digest":digest,"config_digest":"sha256:"+"a"*64,
                    "engine_image_id":"sha256:"+"b"*64,"os":"linux","architecture":"amd64"}
            path=root/"bom.json";path.write_text(json.dumps(bom))
            bundle=root/"full";assemble(path,bundle,named_e17_schema=True)
            (bundle/"extra-console.json").write_text("{}")
            files={p.relative_to(bundle).as_posix():sha(p.read_bytes())[7:]
                   for p in bundle.rglob("*") if p.is_file()}
            full={**bom,"images":{**bom["images"],"e17-target":{}}}
            result=project_base(bundle,root/"base",source,full,files)
            self.assertEqual(result,sha((bundle/"manifest.json").read_bytes()))
            self.assertFalse((root/"base"/"extra-console.json").exists())
            wrong=dict(files);wrong["sql/010_e17_lab_ownership.sql"]="0"*64
            with self.assertRaises(ValueError):
                project_base(bundle,root/"wrong",source,full,wrong)
            self.assertFalse((root/"wrong").exists())
            foreign={**full,"images":{**full["images"],"worker":{}}}
            with self.assertRaises(ValueError):
                project_base(bundle,root/"foreign",source,foreign,files)
            self.assertFalse((root/"foreign").exists())
