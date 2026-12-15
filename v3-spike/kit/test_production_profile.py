"""Focused checks for the isolated production configuration contract."""
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location("production_profile",Path(__file__).with_name("production_profile.py"))
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
validate=module.validate_production_profile
Error=module.ProductionProfileError

def profile():
    return {"environment":"PRODUCTION","deployment_id":"aiops-prod-01",
            "core_url":"https://core.example.internal","temporal_address":"temporal.internal:7233",
            "internal_token":"x"*64,"approval_required":True,"audit_enabled":True}

class ProductionProfileTests(unittest.TestCase):
    def test_valid_config_is_non_executing_and_redacted(self):
        result=validate(profile())
        self.assertEqual(result["qualification"],"CONFIG_VALIDATED_ONLY")
        self.assertIs(result["remediation_authorized"],False)
        self.assertNotIn("internal_token",result)
    def test_lab_and_implicit_authorization_rejected(self):
        for changes in ({"environment":"LAB"},{"approval_required":False},{"audit_enabled":False}):
            with self.subTest(changes=changes),self.assertRaises(Error):
                validate({**profile(),**changes})
    def test_bad_endpoint_or_credentials_rejected(self):
        for changes in ({"core_url":"http://core.internal"},
                        {"core_url":"https://user:pass@core.internal"},
                        {"core_url":"https://core.internal/?token=secret"},
                        {"temporal_address":"localhost"},
                        {"temporal_address":"temporal.internal:0"},
                        {"temporal_address":"temporal.internal:65536"},
                        {"temporal_address":"temporal..internal:7233"},
                        {"core_url":"https://core.internal:99999"},
                        {"core_url":"https://core.internal:notaport"},
                        {"internal_token":"changeme"}):
            with self.subTest(changes=changes),self.assertRaises(Error):
                validate({**profile(),**changes})
    def test_unknown_fields_rejected(self):
        with self.assertRaises(Error):
            validate({**profile(),"production_authorized":True})

if __name__=="__main__":
    unittest.main()
