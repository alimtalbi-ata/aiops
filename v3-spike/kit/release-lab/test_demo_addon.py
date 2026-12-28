import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import demo_addon as a


class DemoAddonTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.rows = a.modules()

    def test_existing_catalogs_and_explicit_gaps(self):
        from enterprise_catalog_contract import catalog_projection
        from enterprise_scenarios import CATALOG
        from novashop_lab import catalog
        discovery = [r for m in self.rows.values() if m["kind"] == "coverage"
                     and m["module"].startswith("discovery-") for r in m["data"]]
        self.assertEqual({r["incident_type"] for r in discovery},
                         {r["incident_type"] for r in catalog_projection()["items"]})
        guided = [m for m in self.rows.values() if m["kind"] == "guided-scenario"]
        self.assertEqual(len(guided), 43)
        self.assertEqual(len([m for m in self.rows.values() if m["kind"] == "campaign-scenario"]),
                         len(CATALOG))
        self.assertEqual(len([m for m in self.rows.values() if m["kind"] == "instrumented-scenario"]),
                         len(catalog()))
        self.assertTrue({"scenario-san-multipath-degraded", "scenario-nas-quota-exhaustion",
                         "scenario-novashop-s3-down", "scenario-esxi-host-down"} <= self.rows.keys())
        power = self.rows["facilities-power"]["data"]
        from enterprise_datacenter_scenarios import FACILITIES_SCENARIOS
        self.assertEqual({r["incident_type"] for r in power}, {r[0] for r in FACILITIES_SCENARIOS})
        self.assertTrue(all(r["state"] == "GUIDED_MODEL_AVAILABLE" for r in power))
        for row in power:
            self.assertIn(row["scenario_module"], self.rows)
            self.assertEqual(self.rows[row["scenario_module"]]["requires_modules"], ["seed-datacenter"])
        for row in self.rows.values():
            self.assertIs(row["production_authorized"], False)
            self.assertIs(row["runtime_qualification_attested"], False)
            self.assertEqual(row["l4"], "HOLD")

    def test_deterministic_layout_and_no_binary_layers(self):
        old = a.build(self.root / "old")
        new = a.build(self.root / "new")
        self.assertEqual(old, new)
        self.assertEqual((self.root / "old/index.json").read_bytes(),
                         (self.root / "new/index.json").read_bytes())
        self.assertEqual(a.plan(old, new)["changed"], [])
        self.assertEqual(a.plan(old, new)["requalify"], [])
        index = json.loads((self.root / "old/index.json").read_bytes())
        for desc in index["manifests"]:
            manifest = json.loads((self.root / "old/blobs/sha256" / desc["digest"][7:]).read_bytes())
            self.assertEqual([r["mediaType"] for r in manifest["layers"]], [a.LAYER])
        refs = {m["data"]["image"] for m in self.rows.values() if m["kind"] == "external-image-reference"}
        self.assertEqual(refs, set(a.NOVA_IMAGES.values()))

    def test_granular_config_update_and_dependency_requalification(self):
        old = a.build(self.root / "old")
        rows = copy.deepcopy(self.rows)
        item = rows["novashop-service-nginx"]
        item["configuration"]["v3-spike/qa/novashop/nginx/default.conf"] += "\n# update\n"
        with patch.object(a, "modules", return_value=rows):
            new = a.build(self.root / "new")
        diff = a.plan(old, new)
        self.assertEqual(diff["changed"], ["novashop-service-nginx"])
        self.assertEqual(diff["requalify"], ["novashop-service-nginx", "scenario-novashop-gateway-down"])
        self.assertIn("scenario-novashop-s3-down", diff["unchanged"])
        self.assertFalse(diff["enterprise_restart"])
        self.assertFalse(diff["apply_authorized"])

    def test_facilities_update_is_granular_and_seed_chain_is_ordered(self):
        old = a.build(self.root / "old")
        rows = copy.deepcopy(self.rows)
        self.assertEqual(rows["seed-datacenter"]["requires_modules"], ["seed-expanded"])
        target = "scenario-ups-battery-degraded"
        rows[target]["data"]["messages"]["log"] += " (reference context)"
        with patch.object(a, "modules", return_value=rows):
            new = a.build(self.root / "new")
        diff = a.plan(old,new)
        self.assertEqual(diff["changed"], [target])
        self.assertEqual(diff["requalify"], ["facilities-power", target])
        self.assertFalse(diff["enterprise_restart"])
        self.assertIn("scenario-nas-quota-exhaustion",diff["unchanged"])

    def test_storage_guided_coverage_and_granular_update(self):
        from storage_vendor_catalog import storage_catalog
        rows=self.rows["storage-guided"]["data"]
        canonical={r["canonical_incident_type"] for r in storage_catalog()["incidents"]}
        self.assertEqual({r["incident_type"] for r in rows},canonical)
        self.assertEqual(len(rows),16)
        self.assertEqual(set(self.rows["storage-guided"]["requires_modules"]),{r["scenario_module"] for r in rows})
        for row in rows:
            self.assertEqual(self.rows[row["scenario_module"]]["requires_modules"],["seed-datacenter"])
        old=a.build(self.root/"old")
        updated=copy.deepcopy(self.rows)
        target="scenario-object-auth-failure"
        updated[target]["data"]["messages"]["log"]+=" (reference context)"
        with patch.object(a,"modules",return_value=updated):
            new=a.build(self.root/"new")
        diff=a.plan(old,new)
        self.assertEqual(diff["changed"],[target])
        self.assertEqual(diff["requalify"],[target,"storage-guided"])
        self.assertIn("scenario-san-controller-down",diff["unchanged"])
        self.assertIn("scenario-nas-node-failure",diff["unchanged"])
        self.assertFalse(diff["enterprise_restart"])

    def test_refuse_tampering_and_missing_dependency(self):
        out = self.root / "layout"
        a.build(out)
        index = json.loads((out / "index.json").read_bytes())
        path = out / "blobs/sha256" / index["manifests"][0]["digest"][7:]
        path.write_bytes(path.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "integrity"):
            a.validate(out)
        rows = copy.deepcopy(self.rows)
        del rows["seed-base"]
        with patch.object(a, "modules", return_value=rows):
            with self.assertRaisesRegex(ValueError, "dependency"):
                a.build(self.root / "broken")

    def test_refuse_privilege_escalation(self):
        rows = copy.deepcopy(self.rows)
        rows["facilities-power"]["production_authorized"] = True
        with patch.object(a, "modules", return_value=rows):
            with self.assertRaisesRegex(ValueError, "contract"):
                a.build(self.root / "invalid")

    def test_render_novashop_requires_complete_digest_lock(self):
        layout = self.root / "layout"
        a.build(layout)
        lock = {component: image.rsplit(":", 1)[0] + "@sha256:" + "a"*64
                for component, image in a.NOVA_IMAGES.items()}
        out = self.root / "rendered"
        report = a.render_novashop(layout, lock, out)
        stack = (out / "stack.yml").read_text()
        self.assertNotIn("@IMAGE_", stack)
        self.assertEqual(stack.count(lock["api"]), 2)
        for ref in lock.values():
            self.assertIn(ref, stack)
        self.assertTrue((out / "nginx/default.conf").is_file())
        self.assertFalse(report["deployment_authorized"])
        with self.assertRaisesRegex(ValueError, "all eight"):
            a.render_novashop(layout, {}, self.root / "missing")
        lock["s3"] = "different/image@sha256:" + "a"*64
        with self.assertRaisesRegex(ValueError, "repository mismatch"):
            a.render_novashop(layout, lock, self.root / "wrong")
        self.assertFalse((self.root / "wrong").exists())

    def test_operator_catalog_is_verified_read_only_projection(self):
        layout = self.root / "catalog"
        rows = a.build(layout)
        report = a.operator_catalog(layout)
        categories = {"instrumented-scenario": "instrumented",
                      "guided-scenario": "guided",
                      "campaign-scenario": "historical",
                      "qualification": "qualification", "coverage": "coverage"}
        expected = {n for n, r in rows.items() if r["kind"] in categories}
        entries = report["entries"]
        self.assertEqual([r["module"] for r in entries], sorted(expected))
        self.assertEqual(report["module_count"], len(rows))
        self.assertEqual(report, a.operator_catalog(layout))
        for key, value in a.FENCES.items():
            self.assertEqual(report[key], value)
        for entry in entries:
            name = entry["module"]
            self.assertEqual(set(entry), {"module", "digest", "category",
                             "requires_modules", "qualification_state",
                             "execution_authorized"})
            self.assertEqual(entry["digest"], rows[name]["digest"])
            self.assertEqual(entry["category"], categories[rows[name]["kind"]])
            self.assertEqual(entry["requires_modules"], sorted(a.closure(name, rows)))
            self.assertIs(entry["execution_authorized"], False)
            self.assertEqual(entry["qualification_state"], "NOT_ATTESTED")

    def test_operator_catalog_refuses_corrupted_layout(self):
        layout = self.root / "catalog"
        a.build(layout)
        index = json.loads((layout / "index.json").read_bytes())
        blob = layout / "blobs/sha256" / index["manifests"][0]["digest"][7:]
        blob.write_bytes(blob.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "integrity"):
            a.operator_catalog(layout)

    def test_granular_enterprise_bom(self):
        def bom():
            return {"classification": "DISPOSABLE_POC_IMAGE_BOM", "production_authorized": False,
                    "images": {name: {"manifest_digest": "sha256:" + "a"*64,
                                      "reference": "registry/" + name + "@sha256:" + "a"*64,
                                      "os": "linux", "architecture": "amd64"} for name in a.BASE_SERVICES}}
        old, new = bom(), bom()
        new["images"]["gamma"].update(manifest_digest="sha256:" + "b"*64,
                                      reference="registry/gamma@sha256:" + "b"*64)
        self.assertEqual(a.bom_plan(old, new)["changed"], ["gamma"])
        self.assertFalse(a.bom_plan(old, new)["apply_authorized"])
        new["images"]["gamma"]["reference"] = "registry/gamma:latest"
        with self.assertRaisesRegex(ValueError, "unresolved"):
            a.bom_plan(old, new)


if __name__ == "__main__":
    unittest.main()
