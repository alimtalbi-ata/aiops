"""Verify the sealed observability inputs without Docker or runtime replay."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from named_e17_observability import signed_assets
from runtime_payload import sha

class Tests(unittest.TestCase):
    def test_exact_support_assets(self):
        names=("multiconsole/alert-prometheus.yml","observability/grafana-datasource.yml",
               "observability/grafana-provider.yml","observability/grafana-dashboard.json")
        with tempfile.TemporaryDirectory() as temp:
            bundle=Path(temp).resolve()
            data={}
            for name in names:
                path=bundle/name
                path.parent.mkdir(exist_ok=True)
                path.write_text(name)
                data[name]=hashlib.sha256(path.read_bytes()).hexdigest()
            manifest=bundle/"console-distribution-manifest.json"
            manifest.write_text(json.dumps({"classification":"V3_FULL_ENTERPRISE_BUNDLE_CONTENT",
                    "production_authorized":False,"files":data}))
            pin=sha(manifest.read_bytes())
            self.assertEqual(signed_assets(bundle,pin),{name:name for name in names})
            (bundle/names[0]).write_text("foreign")
            with self.assertRaises(ValueError):signed_assets(bundle,pin)
            with self.assertRaises(ValueError):signed_assets(bundle,"sha256:"+"0"*64)
