"""Stage the reviewed private E17 closure, then import from staged files only."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("stage",HERE/"stage-e17-target.py")
stage=importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)
REF="127.0.0.1:15080/aiops-v3/worker@sha256:"+"a"*64
REPO=HERE.parents[2]


class NamedTargetContext(unittest.TestCase):
    def test_exact_private_inventory_and_staged_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            old=root/"legacy"
            named=root/"named"
            with contextlib.redirect_stdout(io.StringIO()):
                legacy=stage.stage(REPO/"v3-spike",old,REF)
                report=stage.stage(REPO/"v3-spike",named,REF,named_owner=True,
                                   wheelhouse=Path(os.environ["E17_WHEELHOUSE"]))
            self.assertEqual(set(report["files"])-set(legacy["files"]),
                             {"vertical/"+n for n in stage.PRIVATE} | {"kit/"+n for n in stage.NAMED_KIT} | {"wheels/"+p.name for p in Path(os.environ["E17_WHEELHOUSE"]).iterdir()} | {"wheels/requirements.lock"})
            required_read = {"vertical/portal/e17_read_permission.py",
                             "vertical/portal/e17_core_read_source.py",
                             "vertical/portal/e17_owner_resolver.py",
                             "vertical/portal/e17_run_ownership_store.py",
                             "vertical/portal/e17_read_scope.py"}
            self.assertLessEqual(required_read,set(report["files"]))
            self.assertTrue(required_read.isdisjoint(legacy["files"]))
            self.assertEqual(stage.validate_report(report,named_owner=True),report)
            with self.assertRaises(ValueError):
                stage.validate_report(report)
            self.assertFalse((named/"vertical/portal/main.py").exists())
            for name in stage.PRIVATE:
                raw=(REPO/"app"/name).read_bytes()
                self.assertEqual((named/"vertical"/name).read_bytes(),raw)
                self.assertEqual(report["files"]["vertical/"+name],hashlib.sha256(raw).hexdigest())
            for name in stage.NAMED_KIT:
                self.assertEqual((named/"kit"/name).read_bytes(),(REPO/"v3-spike/kit"/name).read_bytes())
            docker=(named/"Dockerfile").read_text()
            self.assertIn('CMD ["-m", "portal.e17_named_runtime"]',docker)
            self.assertIn("USER 1000:1000",docker)
            self.assertIn("--no-index",docker)
            self.assertIn("--require-hashes",docker)
            for name in report["files"]:
                if name.startswith("wheels/"):
                    self.assertEqual(hashlib.sha256((named/name).read_bytes()).hexdigest(),report["files"][name])
            with self.assertRaises(ValueError):
                stage.stage(REPO/"v3-spike",root/"missing-wheelhouse",REF,named_owner=True)
            # Stand-in for the shared modules supplied by the Worker base.
            # Import only from the staged context and this detached base copy.
            base=root/"base"
            shutil.copytree(REPO/"app/shared",base/"shared",ignore=shutil.ignore_patterns("__pycache__"))
            verifier=root/"verify.py"
            shutil.copyfile(HERE/"verify-e17-image-imports.py",verifier)
            reportpath=root/"report.json"
            reportpath.write_text(json.dumps(report))
            script="import sys,runpy,json; from pathlib import Path; sys.path.insert(0,sys.argv[1]); v=runpy.run_path(sys.argv[2]); print(v['verify'](Path(sys.argv[3]),json.loads(Path(sys.argv[4]).read_text())))"
            env={**os.environ,"AIOPS_INTERNAL_TOKEN":"synthetic-ci-local-only-never-production"}
            result=subprocess.run([sys.executable,"-I","-B","-c",script,str(base),str(verifier),
                                  str(named),str(reportpath)],cwd=root,env=env,capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
