import unittest
import hashlib
import json
from unittest.mock import patch
import demo_native_evidence as m

def rows():
    return [{"evidence_id":"EVD-%016X"%i,"payload_hash":"%064x"%i} for i in range(4)]

def scenario_data(receipt, scenario):
    phases=[dict(row, phase=phase) for row,phase in zip(rows(),("baseline","incident","log","event"))]
    binding={"classification":"MODEL_GENERATED_SCENARIO_READBACK","scenario_id":scenario,
             "tick":1,"state":"COMPLETE_MODELED_WINDOW","missing_phases":[],
             "run_id":receipt["run_id"],"incident_id":receipt["incident_id"],
             "root":"NODE-CI-ENT-SAN-PAR","phases":phases,"measurement_performed":False,
             "observed_outage_established":False,"causality_established":False,"action_authorized":False,
             "production_authorized":False,"operational_decision":"DENY","worker_submission":None}
    def seal():
        body={k:v for k,v in binding.items() if k!="binding_sha256"}
        binding["binding_sha256"]=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    seal()
    return {"enterprise_context":{"run_id":receipt["run_id"],"incident_id":receipt["incident_id"],
                                  "root":binding["root"],"scenario_bindings":[binding]}},binding,seal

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

            # Never accept a foreign signed Enterprise source or producer run.
            for source, producer in (("b812ad4b412b55571aadc262c4fdd3e6d490e252",50532633100),
                                     (m.SOURCE,48168782921)):
                with self.assertRaises(ValueError):
                    m.scope("http://127.0.0.1:18080",source,producer)

    def test_readback(self):
        items=rows()
        receipt={"run_id":"RUN-0123456789ABCDEF","incident_id":"INC-test","evidence":m.refs(items)}
        data={"core":{"run":{"run_id":receipt["run_id"],"incident_id":receipt["incident_id"],"mode":"DEMO"}},
              "production_authorized":False,"context":{"evidence":items},
              "copilot":{"operational_decision":"DENY","sources":rows(),
                         "production_authorized":False,"run_id":receipt["run_id"],
                         "incident_id":receipt["incident_id"]}}
        data.update(scenario_data(receipt,m.SCENARIOS[0])[0])
        with patch.object(m,"scope"),patch.object(m,"request",return_value=data):
            self.assertTrue(m.readback("unused",m.SOURCE,50532633100,receipt,m.SCENARIOS[0]))
            data["copilot"]["sources"][0]["payload_hash"]="f"*64
            with self.assertRaises(ValueError):
                m.readback("unused",m.SOURCE,50532633100,receipt,m.SCENARIOS[0])

    def test_publish_pins_scenario_hash(self):
        item={"core":{"run":{"run_id":"RUN-0123456789ABCDEF","incident_id":"INC-test","mode":"DEMO"},
                      "policy":"DENY","production_authorized":False},
              "stored_evidence":rows(),"production_authorized":False}
        with patch.object(m,"scope"),patch.object(m,"request",return_value=item), \
                patch.object(m,"readback",return_value="a"*64) as readback:
            result=m.publish("unused",m.SOURCE,50532633100,m.SCENARIOS[2])
            self.assertEqual(result["scenario_binding_sha256"],"a"*64)
            self.assertEqual(readback.call_args.args[-1],m.SCENARIOS[2])

    def test_scenario_provenance(self):
        receipt={"run_id":"RUN-0123456789ABCDEF","incident_id":"INC-test","evidence":m.refs(rows())}
        data,binding,seal=scenario_data(receipt,m.SCENARIOS[0])
        digest=m.scenario_binding(data,receipt,m.SCENARIOS[0])
        receipt["scenario_binding_sha256"]=digest
        self.assertEqual(m.scenario_binding(data,receipt,m.SCENARIOS[0]),digest)
        with self.assertRaisesRegex(ValueError,"provenance"):
            m.scenario_binding(data,receipt,m.SCENARIOS[1])
        for key,value in (("tick",2),("state","INCOMPLETE"),("measurement_performed",True),
                          ("incident_id","INC-foreign"),("worker_submission","foreign")):
            with self.subTest(key=key):
                data,binding,seal=scenario_data(receipt,m.SCENARIOS[0])
                binding[key]=value
                seal()
                with self.assertRaises(ValueError):
                    m.scenario_binding(data,receipt,m.SCENARIOS[0])

    def test_scenario_hash_and_phases(self):
        receipt={"run_id":"RUN-0123456789ABCDEF","incident_id":"INC-test","evidence":m.refs(rows())}
        data,binding,seal=scenario_data(receipt,m.SCENARIOS[0])
        receipt["scenario_binding_sha256"]=binding["binding_sha256"]
        binding["phases"][0]["payload_hash"]="f"*64
        seal()
        with self.assertRaisesRegex(ValueError,"phase Evidence"):
            m.scenario_binding(data,receipt,m.SCENARIOS[0])
        data,binding,seal=scenario_data(receipt,m.SCENARIOS[0])
        binding["phases"][0]["value"]=1
        with self.assertRaisesRegex(ValueError,"hash mismatch"):
            m.scenario_binding(data,receipt,m.SCENARIOS[0])
        seal()
        with self.assertRaisesRegex(ValueError,"hash mismatch"):
            m.scenario_binding(data,receipt,m.SCENARIOS[0])

class CampaignTests(unittest.TestCase):
    def records(self):
        return {scenario:{"run_id":"RUN-%016X"%i,"incident_id":"INC-%d"%i,"scenario_binding_sha256":"%064x"%i,
                          "evidence":{"EVD-%016X"%(i*4+j):"%064x"%(i*4+j) for j in range(4)}}
                for i,scenario in enumerate(m.SCENARIOS)}

    def test_complete_campaign(self):
        records=self.records()
        with patch.object(m,"publish",side_effect=lambda o,s,p,k:records[k]) as publish:
            self.assertEqual(m.publish_campaign("unused",m.SOURCE,50532633100),records)
            self.assertEqual(publish.call_count,8)
        with patch.object(m,"readback",return_value=True) as readback:
            self.assertTrue(m.readback_campaign("unused",m.SOURCE,50532633100,records))
            self.assertEqual(readback.call_count,8)
            self.assertEqual([call.args[-1] for call in readback.call_args_list],list(m.SCENARIOS))

    def test_duplicate_run(self):
        records=self.records()
        records[m.SCENARIOS[1]]["run_id"]=records[m.SCENARIOS[0]]["run_id"]
        with patch.object(m,"publish",side_effect=lambda o,s,p,k:records[k]):
            with self.assertRaises(ValueError):
                m.publish_campaign("unused",m.SOURCE,50532633100)

    def test_duplicate_evidence_across_scenarios(self):
        records=self.records()
        records[m.SCENARIOS[1]]["evidence"]=records[m.SCENARIOS[0]]["evidence"]
        with patch.object(m,"publish",side_effect=lambda o,s,p,k:records[k]):
            with self.assertRaises(ValueError):
                m.publish_campaign("unused",m.SOURCE,50532633100)

    def test_readback_rejects_reused_campaign_identity_before_http(self):
        for field in ("run_id", "incident_id", "evidence"):
            with self.subTest(field=field):
                records=self.records()
                records[m.SCENARIOS[1]][field]=records[m.SCENARIOS[0]][field]
                with patch.object(m,"readback") as readback:
                    with self.assertRaisesRegex(ValueError,"distinct campaign identities"):
                        m.readback_campaign("unused",m.SOURCE,50532633100,records)
                    readback.assert_not_called()

    def test_readback_rejects_unbalanced_evidence_counts(self):
        records=self.records()
        first, second=m.SCENARIOS[:2]
        key=next(iter(records[first]["evidence"]))
        records[second]["evidence"][key]=records[first]["evidence"].pop(key)
        with patch.object(m,"readback") as readback:
            with self.assertRaisesRegex(ValueError,"distinct campaign identities"):
                m.readback_campaign("unused",m.SOURCE,50532633100,records)
            readback.assert_not_called()

    def test_incomplete_campaign(self):
        records=self.records()
        records.pop(m.SCENARIOS[0])
        with patch.object(m,"readback") as readback:
            with self.assertRaises(ValueError):
                m.readback_campaign("unused",m.SOURCE,50532633100,records)
            readback.assert_not_called()

if __name__=="__main__":
    unittest.main()

