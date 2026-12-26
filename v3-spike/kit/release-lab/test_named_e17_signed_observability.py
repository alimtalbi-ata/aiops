"""Verify the sealed observability inputs without Docker or runtime replay."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from named_e17_observability import signed_assets
from runtime_payload import sha

class Tests(unittest.TestCase):

    def test_command_center_source_panel_contract(self):
        """Guard the exact source payload before a new signed bundle is assembled."""
        dashboard=Path(__file__).resolve().parents[1]/"observability/grafana-dashboard.json"
        doc=json.loads(dashboard.read_text())
        self.assertEqual(doc["uid"],"aiops-v3-lab")
        panels=doc["panels"]
        self.assertEqual(len(panels),16)
        self.assertEqual({p["id"] for p in panels},set(range(1,17)))
        jobs='job=~"v3-(core|twin|evidence|policy|worker)"'
        expected={
            13:f'1 - up{{{jobs}}}',
            14:f'100 * avg_over_time(up{{{jobs}}}[15m])',
            15:f'scrape_duration_seconds{{{jobs}}}',
            16:f'scrape_samples_scraped{{{jobs}}}',
        }
        for panel in panels:
            if panel["id"] in expected:
                self.assertEqual([t["expr"] for t in panel["targets"]],[expected[panel["id"]]])

    def test_new_bundle_preserves_dashboard_bytes_and_rejects_tampering(self):
        """Simulate a freshly staged support closure; no historical bundle is changed."""
        kit=Path(__file__).resolve().parents[1]
        names=("multiconsole/alert-prometheus.yml","observability/grafana-datasource.yml",
               "observability/grafana-provider.yml","observability/grafana-dashboard.json")
        with tempfile.TemporaryDirectory() as temp:
            bundle=Path(temp).resolve()
            digests={}
            for name in names:
                path=bundle/name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes((kit/name).read_bytes())
                digests[name]=hashlib.sha256(path.read_bytes()).hexdigest()
            manifest=bundle/"console-distribution-manifest.json"
            manifest.write_text(json.dumps({"classification":"V3_FULL_ENTERPRISE_BUNDLE_CONTENT",
                    "production_authorized":False,"files":digests}))
            pin=sha(manifest.read_bytes())
            sealed=signed_assets(bundle,pin)
            self.assertEqual(sealed["observability/grafana-dashboard.json"],
                             (kit/"observability/grafana-dashboard.json").read_text())
            dashboard=json.loads(sealed["observability/grafana-dashboard.json"])
            self.assertEqual(dashboard["uid"],"aiops-v3-lab")
            self.assertEqual({p["id"] for p in dashboard["panels"]},set(range(1,17)))
            (bundle/"observability/grafana-dashboard.json").write_text("{}")
            with self.assertRaises(ValueError):
                signed_assets(bundle,pin)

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
