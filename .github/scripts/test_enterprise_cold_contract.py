"""Static preflight of the exact signed-support campaign; never invokes Docker."""
import ast
from pathlib import Path
import re
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[2]
SCRIPT=ROOT/"v3-spike/kit/release-lab/enterprise_oci_campaign.sh"
PAYLOAD=SCRIPT.with_name("runtime_payload.py")
WORKFLOW=ROOT/".github/workflows/v3-e17-target-bom-ci.yml"

class ColdContract(unittest.TestCase):
    def test_bash_syntax(self):
        subprocess.run(["bash","-n",str(SCRIPT)],check=True,timeout=10)

    def test_embedded_python_syntax(self):
        source=SCRIPT.read_text()
        snippets=re.findall(r"^python3? [^\n]*<<'PY'\n(.*?)^PY$",source,re.M|re.S)
        # Seven original blocks plus installed GAMMA readback and database integrity.
        self.assertEqual(len(snippets),9)
        for snippet in snippets:
            ast.parse(snippet)

    def test_no_checkout_or_product_build(self):
        script=SCRIPT.read_text()
        self.assertNotRegex(script,r"(?m)\bdocker\s+build\b|\bgit\s+(?:clone|checkout|archive)\b|GITHUB_WORKSPACE:|compose\.poc-source")
        self.assertNotRegex(script,r"(?m)--build(?:\s|$)")
        for line in script.splitlines():
            if '"${compose[@]}" up ' in line:
                self.assertIn("--no-build",line)
                self.assertIn("--pull never",line)
        self.assertIn("enterprise-cold-pull.json",script)
        self.assertIn('status["pull_receipt_sha256"]==digest(pull_raw)[7:]',script)
        self.assertIn("enterprise-cold-runtime-status.json",script)
        self.assertIn("enterprise_oci_campaign.sh",PAYLOAD.read_text())
        self.assertIn("compose.enterprise-proxy-lab.yml",PAYLOAD.read_text())

    def test_restart_receipt_stays_private_and_browser_has_no_host_bind(self):
        script=SCRIPT.read_text()
        self.assertIn("umask 077",script)
        self.assertNotIn("enterprise-restart-report.json:/restart.json",script)
        self.assertNotIn('("bind","/restart.json")',script)
        self.assertIn("os.O_EXCL|os.O_NOFOLLOW,0o600",script)
        self.assertIn("stat.S_IMODE(s.st_mode)==0o600",script)
        self.assertIn("hashlib.sha256(p.read_bytes()).hexdigest()==sys.argv[1]",script)
        self.assertIn("/report/enterprise-worker-report.json /report/enterprise-restart-report.json /captures",script)
        self.assertIn('if m["Destination"]=="/report"',script)

    def test_cold_job_receipts_only(self):
        workflow=WORKFLOW.read_text().split("  enterprise-cold-pull:",1)[1]
        self.assertNotIn("actions/checkout",workflow)
        self.assertNotRegex(workflow,r"\bdocker\s+build\b")
        self.assertIn('enterprise_oci_campaign.sh"',workflow)
        self.assertNotIn("/enterprise-runtime/\n",workflow)
        self.assertIn("/enterprise-runtime/enterprise-gamma-captures/",workflow)

if __name__=="__main__":
    unittest.main()
