"""Minimal isolated production preflight tests, no network or container effects."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("production_preflight",Path(__file__).with_name("production_preflight.py"))
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def config():
    return {"environment":"PRODUCTION","deployment_id":"aiops-prod-01",
            "core_url":"https://core.example.internal","temporal_address":"temporal.internal:7233",
            "internal_token":"x"*64,"approval_required":True,"audit_enabled":True}

class ProductionPreflightTests(unittest.TestCase):
    def test_valid_config_redacts_secret(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"profile.json"
            path.write_text(json.dumps(config()))
            path.chmod(0o600)
            result=module.inspect_profile(path)
            self.assertEqual(result["qualification"],"CONFIG_VALIDATED_ONLY")
            self.assertNotIn("internal_token",result)
            self.assertFalse(result["remediation_authorized"])
    def test_rejects_world_readable_config(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"profile.json"
            path.write_text(json.dumps(config()))
            path.chmod(0o644)
            with self.assertRaises(module.ProductionProfileError):
                module.inspect_profile(path)
    def test_rejects_symlink_and_oversized_config(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"profile.json"
            path.write_text(json.dumps(config()))
            path.chmod(0o600)
            link=Path(root)/"linked.json"
            link.symlink_to(path)
            with self.assertRaises(module.ProductionProfileError):
                module.inspect_profile(link)
            path.write_text(" "*16385)
            with self.assertRaises(module.ProductionProfileError):
                module.inspect_profile(path)

if __name__=="__main__":
    unittest.main()
