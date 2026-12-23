import unittest
import hashlib
import json
from pathlib import Path
import sys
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

    def test_converged_scope_exact_identity(self):
        source = "628ff586c1acfba02b197a5f92c9bfa1ce9cb930"
        producer = 51316178003
        branch = "lab/demo-enterprise-converged-20261223"
        endpoint = "http://127.0.0.1:18080"
        env = {"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted","GITHUB_REF_NAME":branch}
        with patch.dict(m.os.environ,env,clear=True), patch.object(m.os,"getuid",return_value=1001):
            m.scope(endpoint,source,producer)
            for s,p,b in ((source,50532633100,branch),(m.SOURCE,producer,branch),
                          (source,producer,m.BRANCH),(m.SOURCE,50532633100,branch)):
                with self.subTest(source=s,producer=p,branch=b), patch.dict(m.os.environ,{"GITHUB_REF_NAME":b}):
                    with self.assertRaisesRegex(ValueError,"LAB scope"):
                        m.scope(endpoint,s,p)
            for key,value in (("GITHUB_ACTIONS","false"),("RUNNER_ENVIRONMENT","self-hosted")):
                with patch.dict(m.os.environ,{key:value}), self.assertRaisesRegex(ValueError,"LAB scope"):
                    m.scope(endpoint,source,producer)
            with patch.object(m.os,"getuid",return_value=0), self.assertRaisesRegex(ValueError,"LAB scope"):
                m.scope(endpoint,source,producer)
            for port in (7770,7777,7790):
                with self.assertRaisesRegex(ValueError,"isolated endpoint"):
                    m.scope("http://127.0.0.1:"+str(port),source,producer)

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
        foreign_data,foreign_binding,seal=scenario_data(receipt,m.SCENARIOS[0])
        foreign_data["enterprise_context"]["root"]=foreign_binding["root"]="NODE-CI-ENT-NAS-LYO"
        seal()
        with self.assertRaisesRegex(ValueError,"provenance"):
            m.scenario_binding(foreign_data,receipt,m.SCENARIOS[0])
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

class PinnedProducerContractTests(unittest.TestCase):
    def test_real_generator_crosswalk_rejects_all_wrong_scenario_assignments(self):
        # The eight source modules were checked byte-for-byte by Git blob SHA
        # against signed producer 7001b19 before introducing this test.
        vertical = Path(__file__).resolve().parents[2] / "vertical"
        with patch.object(sys, "path", [str(vertical), *sys.path]):
            from enterprise_datacenter_scenarios import batch
            from enterprise_scenario_crosswalk import bind_modeled_timeline
            from enterprise_context import digest
            rejected = 0
            for i, scenario in enumerate(m.SCENARIOS):
                rows = batch(scenario, 1, "2026-01-01T10:00:00Z")
                rid = "RUN-%016X" % i
                iid = "INC-CI-INGEST-%032x" % i
                timeline = [{"source": r["kind"] + ":" + r["source"],
                             "resource": r["resource"], "event_id": r["id"],
                             "evidence_id": "EVD-%016X" % (i * 4 + j),
                             "payload_hash": digest(r), **r["enterprise"]}
                            for j, r in enumerate(rows)]
                root = rows[0]["resource"]
                bindings = bind_modeled_timeline(timeline, run_id=rid, incident_id=iid, root=root)
                response = {"enterprise_context": {"run_id": rid, "incident_id": iid,
                            "root": root, "scenario_bindings": bindings}}
                receipt = {"run_id": rid, "incident_id": iid,
                           "evidence": {r["evidence_id"]: r["payload_hash"] for r in timeline}}
                with self.subTest(scenario=scenario):
                    actual = m.scenario_binding(response, receipt, scenario)
                    self.assertEqual(actual, bindings[0]["binding_sha256"])
                    receipt["scenario_binding_sha256"] = actual
                    self.assertEqual(m.scenario_binding(response, receipt, scenario), actual)
                for other in m.SCENARIOS:
                    if other != scenario:
                        with self.subTest(scenario=scenario, incorrect=other):
                            with self.assertRaisesRegex(ValueError, "provenance"):
                                m.scenario_binding(response, receipt, other)
                            rejected += 1
            self.assertEqual(rejected, 56)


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

