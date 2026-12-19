import hashlib
import pathlib
import tempfile
import unittest
from full_enterprise_campaign_recipe import render_campaign

class CampaignRecipeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = pathlib.Path(self.temp.name)/"recipe.sh"
        self.original = '''#!/bin/bash
historical_admission
export V3_DB_PASSWORD=fixture
out={"classification":"V3_ENTERPRISE_CONSOLE_BUSINESS_LAB" if os.environ.get("V3_CONSOLE_BUSINESS")=="1" else "V3_ENTERPRISE_COLD_RUNTIME_LAB"}
if os.environ.get("V3_CONSOLE_BUSINESS")=="1":
    a=os.environ["V3_EXPECTED_CONSOLE_RECEIPT"]
    b=os.environ["V3_EXPECTED_CONSOLE_ARCHIVE"]
    c=os.environ["V3_EXPECTED_CONSOLE_DAEMON"]
'''
    def render(self, value):
        raw=value.encode()
        self.path.write_bytes(raw)
        return render_campaign(self.path,hashlib.sha256(raw).hexdigest())
    def test_exact_recipe(self):
        body=self.render(self.original)
        self.assertNotIn("historical_admission",body)
        self.assertIn("V3_FULL_ENTERPRISE_APPLIANCE_LAB",body)
        self.assertIn("V3_FULL_RECEIPT_SHA",body)
        self.assertIn("V3_FULL_ARCHIVE_SHA",body)
        self.assertIn("V3_FULL_RECEIVER_DAEMON",body)
        self.assertEqual(self.path.read_text(),self.original)
    def test_changed_bytes(self):
        self.path.write_text(self.original)
        with self.assertRaises(ValueError):
            render_campaign(self.path,"0"*64)
    def test_missing_marker(self):
        with self.assertRaises(ValueError):
            self.render(self.original.replace("export V3_DB_PASSWORD=","export OTHER="))
    def test_duplicate_marker(self):
        with self.assertRaises(ValueError):
            self.render(self.original+"export V3_DB_PASSWORD=duplicate\n")
    def test_unknown_receipt_contract(self):
        with self.assertRaises(ValueError):
            self.render(self.original.replace("V3_EXPECTED_CONSOLE_RECEIPT","OTHER"))

    def test_repository_recipe_syntax(self):
        import subprocess
        recipe=pathlib.Path(__file__).with_name('enterprise_oci_campaign.sh')
        raw=recipe.read_bytes()
        body=render_campaign(recipe,hashlib.sha256(raw).hexdigest())
        subprocess.run(['bash','-n'],input=body,text=True,check=True,timeout=30)
        self.assertIn('enterprise-gamma-installed-readback.json',body)
        self.assertIn('production_authorized',body)
        self.assertEqual(recipe.read_bytes(),raw)
