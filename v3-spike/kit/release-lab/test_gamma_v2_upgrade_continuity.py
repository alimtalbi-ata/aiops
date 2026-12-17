import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from gamma_v2_upgrade_inventory import enterprise
from gamma_v2_upgrade_continuity import compare
from gamma_v2_upgrade_state import LAYOUT, validate_state

PROJECT = "v3-lab-enterprise"

class ContinuityTests(unittest.TestCase):
    def setUp(self):
        self.a = dict(project=PROJECT, daemon="engine", services={}, volumes=[])
        for i, (service, (suffix, dest)) in enumerate(LAYOUT.items()):
            name = PROJECT + "_" + suffix if suffix else str(i)*64
            self.a["volumes"].append(name)
            self.a["services"][service] = dict(volumes=[dict(name=name, destination=dest, rw=True)])
        self.b = copy.deepcopy(self.a)

    def test_report(self):
        result = compare({"snapshot": self.a}, self.b)
        self.assertFalse(result["migration_authorized"])
        self.assertFalse(result["data_integrity_verified"])

    def test_swapped_anonymous_volumes(self):
        x, y = [self.b["services"][s]["volumes"][0] for s in ("glpi", "glpi-db")]
        x["name"], y["name"] = y["name"], x["name"]
        with self.assertRaises(ValueError):
            compare(self.a, self.b)

    def test_same_invalid_layout(self):
        self.a["services"]["gamma"]["volumes"][0]["rw"] = False
        with self.assertRaises(ValueError):
            compare(self.a, self.a)

    def test_wrong_daemon(self):
        self.b["daemon"] = "other"
        with self.assertRaises(ValueError):
            compare(self.a, self.b)

    def test_duplicate(self):
        self.b["volumes"].append(self.b["volumes"][0])
        with self.assertRaises(ValueError):
            compare(self.a, self.b)

    @patch("gamma_v2_upgrade_inventory.inventory")
    def test_split_projects(self, inspect):
        extra = dict(daemon="engine", services={"db": {}, "glpi": {}}, volumes=["x","y"])
        base = dict(daemon="engine", services={"core": {}}, volumes=[])
        inspect.side_effect = [base, extra]
        self.assertEqual(set(enterprise(PROJECT)["services"]), {"glpi-db", "glpi", "core"})
        inspect.assert_called_with(PROJECT + "-glpi", verify_images=True)

    @patch("gamma_v2_upgrade_inventory.inventory")
    def test_foreign_engine(self, inspect):
        inspect.side_effect = [dict(daemon="one"), dict(daemon="two")]
        with self.assertRaises(ValueError):
            enterprise(PROJECT)

class StateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        base = self.root / ("base-" + PROJECT)
        extra = self.root / ("business-" + PROJECT + "-glpi")
        for d in (base, extra):
            d.mkdir(mode=0o700)
        self.live = dict(project=PROJECT, daemon="engine")
        binding = dict(self.live, source_sha="src", bom_sha256="bom")
        business = dict(binding, project=PROJECT+"-glpi", base_project=PROJECT, port=18081)
        self.secret = base / "lab.env"
        for path, data in {
            base / "binding.json": json.dumps(binding),
            extra / "binding.json": json.dumps(business),
            self.secret: "V3_DB_PASSWORD="+"a"*48+"\nV3_LAB_TOKEN="+"b"*64,
            base / "observability.env": "V3_GRAFANA_PASSWORD="+"a"*64,
            base / "n8n.env": "V3_N8N_ENCRYPTION_KEY="+"a"*64+"\nV3_N8N_INTAKE_TOKEN="+"b"*64,
            extra / "glpi.env": "GLPI_LAB_DB_PASSWORD="+"a"*48+"\nGLPI_LAB_ROOT_PASSWORD="+"b"*48+"\nGLPI_LAB_PORT=18081"
        }.items():
            path.write_text(data)
            path.chmod(0o600)

    def check(self):
        return validate_state(self.root, self.live, "src", "bom")

    def test_valid(self):
        self.assertIsNone(self.check())

    def test_binding(self):
        self.live["daemon"] = "other"
        with self.assertRaises(ValueError):
            self.check()

    def test_permissions(self):
        self.secret.chmod(0o644)
        with self.assertRaises(ValueError):
            self.check()

    def test_link(self):
        other = self.secret.rename(self.root / "other")
        self.secret.symlink_to(other)
        with self.assertRaises(ValueError):
            self.check()

    def test_duplicate_redacted(self):
        self.secret.write_text(self.secret.read_text()+"\nV3_LAB_TOKEN=private")
        with self.assertRaises(ValueError) as error:
            self.check()
        self.assertNotIn("TOKEN", str(error.exception))
        self.assertNotIn("=private", str(error.exception))
