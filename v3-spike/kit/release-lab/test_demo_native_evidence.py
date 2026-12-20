import unittest
from unittest.mock import patch
import demo_native_evidence as m

def rows():
    return [{"evidence_id":"EVD-%016X"%i,"payload_hash":"%064x"%i} for i in range(4)]

class NativeEvidenceTests(unittest.TestCase):
    def test_four_refs(self):
        self.assertEqual(len(m.refs(rows())),4)

    def test_duplicate(self):
        items=rows()
        items[3]=items[0]
        with self.assertRaises(ValueError):
            m.refs(items)

    def test_invalid_hash(self):
        items=rows()
        items[0]["payload_hash"]="invalid"
        with self.assertRaises(ValueError):
            m.refs(items)

    def test_scope(self):
        env={"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted","GITHUB_REF_NAME":m.BRANCH}
        with patch.dict(m.os.environ,env,clear=True), patch.object(m.os,"getuid",return_value=1001):
            m.scope("http://127.0.0.1:18080",m.SOURCE,50532633100)
            for endpoint in ("http://127.0.0.1:7770","http://example.org:18080","http://127.0.0.1:18080/x"):
                with self.assertRaises(ValueError):
                    m.scope(endpoint,m.SOURCE,50532633100)

    def test_readback(self):
        items=rows()
        receipt={"run_id":"RUN-0123456789ABCDEF","incident_id":"INC-test","evidence":m.refs(items)}
        data={"core":{"run":{"run_id":receipt["run_id"],"incident_id":receipt["incident_id"],"mode":"DEMO"}},
              "production_authorized":False,"context":{"evidence":items},
              "copilot":{"operational_decision":"DENY","sources":rows()}}
        with patch.object(m,"scope"),patch.object(m,"request",return_value=data):
            self.assertTrue(m.readback("unused",m.SOURCE,50532633100,receipt))
            data["copilot"]["sources"][0]["payload_hash"]="f"*64
            with self.assertRaises(ValueError):
                m.readback("unused",m.SOURCE,50532633100,receipt)

if __name__=="__main__":
    unittest.main()
