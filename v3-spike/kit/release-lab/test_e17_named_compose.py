"""Static candidate topology from reviewed kit and synthetic pinned BOMs."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
import assemble
from named_e17_compose import render, main, OPERATOR
from runtime_payload import sha, stage, LAB

class NamedComposeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.source="a"*40
        self.images={name:{"os":"linux","architecture":"amd64",
            "reference":"127.0.0.1:15080/aiops-v3/"+name+"@sha256:"+"b"*64,
            **{k:"sha256:"+"b"*64 for k in ("manifest_digest","config_digest","engine_image_id")}}
            for name in (*assemble.SERVICES,"e17-target")}
        self.bom=self.root/"base.json"
        self.target=self.root/"target.json"
        self.context=self.root/"context.json"
        def bom(names):
            return {"classification":"DISPOSABLE_POC_IMAGE_BOM","source_sha":self.source,
                    "production_authorized":False,"images":{n:self.images[n] for n in names}}
        self.bom.write_text(json.dumps(bom(assemble.SERVICES)))
        self.target.write_text(json.dumps(bom(["e17-target"])))
        self.bundle=self.root/"bundle"
        assemble.main(self.bom,self.bundle,named_e17_schema=True)
        s=runpy.run_path(str(Path(__file__).with_name("stage-e17-target.py")))
        names=({"kit/"+n for n in s["KIT"]}|{"vertical/"+n+".py" for n in s["VERTICAL"]}
               |{"vertical/policy/"+n+".py" for n in s["POLICY"]}|{"vertical/"+n for n in s["PRIVATE"]}
               |{"kit/"+n for n in s["NAMED_KIT"]}
               |{"Dockerfile","wheels/requirements.lock"}
               |{"wheels/"+n+"-"+v+"-py3-none-any.whl" for n,v in s["WHEEL_VERSIONS"].items()})
        self.context.write_text(json.dumps({"classification":s["NAMED"],"runtime":"NOT_RUN",
            "production_authorized":False,"worker_base":self.images["worker"]["reference"],
            "files":{n:"c"*64 for n in names}}))

    def hashes(self):
        return dict(bundle_sha=sha((self.bundle/"manifest.json").read_bytes()),
                    target_sha=sha(self.target.read_bytes()),context_sha=sha(self.context.read_bytes()))

    def test_private_profile_from_exported_support_and_compose_config(self):
        support=self.root/"support"
        stage(assemble.REPO,support,self.source,named_e17_schema=True)
        out=self.root/"profile"
        script=support/LAB/"named_e17_compose.py"
        subprocess.run(["python3","-B",str(script),str(self.bundle),str(self.target),str(self.context),
                        str(out),*self.hashes().values()],check=True,cwd=self.root)
        raw,receipt=render(self.bundle,self.target,self.context,**self.hashes())
        self.assertEqual(raw,(out/"compose.named.json").read_bytes())
        self.assertEqual(receipt,json.loads((out/"named-profile.json").read_text()))
        doc=json.loads(raw)
        self.assertEqual(doc["networks"],{"backend":{"internal":True}})
        self.assertEqual(len(doc["services"]),10)
        self.assertTrue(all(not row.get("ports") for row in doc["services"].values()))
        self.assertNotIn("DATABASE_URL",doc["services"]["gamma"]["environment"])
        owner=doc["services"]["e17-target"]
        self.assertEqual(owner["networks"]["backend"]["aliases"],[OPERATOR])
        self.assertEqual(owner["user"],"1000:1000")
        self.assertTrue(all(m["read_only"] for m in owner["volumes"] if m["type"]=="bind"))
        self.assertEqual(receipt["runtime"],"NOT_RUN")
        env={**os.environ,"V3_DB_PASSWORD":"disposable","V3_LAB_TOKEN":"a"*64,
             "V3_E17_ACTIVITY_TOKEN":"b"*64,"V3_E17_LAB_TENANT":"ACME",
             "V3_E17_JWKS_JSON":"{}","V3_E17_TENANT_GROUP_MAP_JSON":"{}",
             "V3_E17_ROLE_GROUP_MAP_JSON":"{}","V3_E17_TLS_DIR":str(self.root/"tls")}
        # Real Compose parser, no daemon calls or container starts.
        cfg=json.loads(subprocess.check_output(["docker","compose","--project-name","v3-e17-named-static",
            "--project-directory",str(self.bundle),"-f",str(out/"compose.named.json"),
            "config","--format","json"],env=env,stderr=subprocess.PIPE,timeout=30))
        self.assertEqual(set(cfg["services"]),set(doc["services"]))
        self.assertTrue(all(not row.get("ports") for row in cfg["services"].values()))
        self.assertTrue(cfg["networks"]["backend"]["internal"])

    def test_foreign_source_worker_and_modified_kit_refused(self):
        original=self.target.read_text()
        value=json.loads(original)
        value["source_sha"]="d"*40
        self.target.write_text(json.dumps(value))
        with self.assertRaises(ValueError):
            render(self.bundle,self.target,self.context,**self.hashes())
        self.target.write_text(original)
        original=self.context.read_text()
        value=json.loads(original)
        value["worker_base"]="127.0.0.1:15080/aiops-v3/worker@sha256:"+"e"*64
        self.context.write_text(json.dumps(value))
        with self.assertRaises(ValueError):
            render(self.bundle,self.target,self.context,**self.hashes())
        self.context.write_text(original)
        (self.bundle/"sql/011_e17_lab_decision_grants.sql").write_text("changed")
        with self.assertRaises(ValueError):
            render(self.bundle,self.target,self.context,**self.hashes())
