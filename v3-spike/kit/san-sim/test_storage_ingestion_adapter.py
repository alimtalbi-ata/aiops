"""Check all 42 Storage fixtures against the existing Enterprise synthetic ingest contract."""
import sys
import hashlib
import json
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2] / "vertical"))
from ingestion_demo import ingest
from multivendor_catalog import catalog
from storage_ingestion_adapter import records, preview, publish_lab

class StorageIngestionTests(unittest.TestCase):
    def test_all_42_scenarios_correlate_without_action(self):
        for row in catalog()["scenarios"]:
            with self.subTest(scenario=row["id"]):
                batch=records(row["id"])
                result=ingest(batch)
                self.assertEqual(len(result["incidents"]),1)
                incident=result["incidents"][0]
                self.assertEqual(incident["alert_count"],4)
                self.assertEqual(incident["policy"],"DENY")
                self.assertEqual(incident["rca"]["status"],"UNKNOWN")
                self.assertFalse(incident["production_authorized"])
                self.assertFalse(preview(row["id"])["enterprise_publication_performed"])
    def test_rejects_unqualified_scenarios_and_invalid_ticks(self):
        for scenario,tick in (("storage.block.unknown.capacity",1),
                              ("storage.block.powermax.capacity",0),
                              ("storage.block.powermax.capacity",10001),
                              ("storage.block.powermax.capacity",True)):
            with self.subTest(scenario=scenario,tick=tick):
                with self.assertRaises(ValueError):
                    records(scenario,tick)
    def test_independent_incident_identity_for_every_scenario_and_tick(self):
        identities = set()
        for row in catalog()["scenarios"]:
            for tick in (1, 2):
                result = ingest(records(row["id"], tick))
                incident = result["incidents"][0]
                self.assertNotIn(incident["id"], identities)
                identities.add(incident["id"])
        self.assertEqual(len(identities), 84)
    def test_explicit_lab_publisher_contract_without_network(self):
        calls = []
        def publisher(batch, core_port, token, evidence_port):
            calls.append((batch, core_port, evidence_port))
            correlation=ingest(batch)
            digest=hashlib.sha256(json.dumps(correlation["incidents"][0],sort_keys=True,separators=(",",":")).encode()).hexdigest()
            return {"core":{"classification":"SYNTHETIC_CANONICAL_RUN",
                            "production_authorized":False,"tenant_acl_qualified":False,
                            "run":{"mode":"DEMO","run_id":"RUN-1234567890ABCDEF",
                                   "incident_id":"INC-CI-INGEST-"+digest[:32]}},
                    "correlation":correlation,
                    "stored_evidence":[{"evidence_id":f"EVIDENCE-{i}",
                                        "payload_hash":f"{i:064x}"} for i in range(4)]}
        key="storage.block.powermax.path-loss"
        receipt=publish_lab(key,1,18110,18112,"x"*40,publisher=publisher)
        self.assertEqual(len(calls),1)
        self.assertEqual(len(calls[0][0]),4)
        self.assertEqual(receipt["evidence_count"],4)
        self.assertFalse(receipt["gamma_readback_qualified"])
        self.assertFalse(receipt["verify_qualified"])
        self.assertFalse(receipt["production_authorized"])
        for ports,token in (((18110,18110),"x"*40),((80,18112),"x"*40),
                            ((18110,18112),"short"),((True,18112),"x"*40)):
            with self.subTest(ports=ports):
                with self.assertRaises(ValueError):
                    publish_lab(key,1,*ports,token,publisher=publisher)
        self.assertEqual(len(calls),1)
        with self.assertRaises(ValueError):
            publish_lab(key,1,18110,18112,"x"*40,
                        publisher=lambda *_:{"core":{"run":{"mode":"DEMO","run_id":"R"}},
                                             "stored_evidence":[]})

    def test_rejects_foreign_or_forged_publication_receipts(self):
        import copy
        key="storage.block.powermax.path-loss"
        def valid(batch, *_):
            correlation=ingest(batch)
            digest=hashlib.sha256(json.dumps(correlation["incidents"][0],sort_keys=True,separators=(",",":")).encode()).hexdigest()
            return {"core":{"classification":"SYNTHETIC_CANONICAL_RUN",
                            "production_authorized":False,"tenant_acl_qualified":False,
                            "run":{"mode":"DEMO","run_id":"RUN-1234567890ABCDEF",
                                   "incident_id":"INC-CI-INGEST-"+digest[:32]}},
                    "correlation":correlation,
                    "stored_evidence":[{"evidence_id":f"EVIDENCE-{i}",
                                        "payload_hash":f"{i:064x}"} for i in range(4)]}
        source=valid(records(key),18110,"x"*40,18112)
        for mutation in ("foreign-scenario","wrong-incident","duplicate-evidence",
                         "production-authorized","wrong-classification","missing-evidence"):
            with self.subTest(mutation=mutation):
                forged=copy.deepcopy(source)
                if mutation=="foreign-scenario":
                    forged["correlation"]=ingest(records("storage.block.powerstore.capacity"))
                elif mutation=="wrong-incident":
                    forged["core"]["run"]["incident_id"]="INC-CI-INGEST-"+"a"*32
                elif mutation=="duplicate-evidence":
                    forged["stored_evidence"][1]=copy.deepcopy(forged["stored_evidence"][0])
                elif mutation=="production-authorized":
                    forged["core"]["production_authorized"]=True
                elif mutation=="wrong-classification":
                    forged["core"]["classification"]="UNVERIFIED"
                else:
                    forged["stored_evidence"].pop()
                with self.assertRaises(ValueError):
                    publish_lab(key,1,18110,18112,"x"*40,
                                publisher=lambda *_:forged)

    def test_standalone_addon_without_enterprise_source_fails_before_network(self):
        from unittest.mock import patch
        key="storage.block.powermax.path-loss"
        with patch("pathlib.Path.is_file", return_value=False):
            with self.assertRaisesRegex(ValueError, "Enterprise canonical validators unavailable"):
                publish_lab(key,1,18110,18112,"x"*40)

    def test_missing_canonical_validator_never_invokes_injected_publisher(self):
        from unittest.mock import patch
        calls=[]
        def publisher(*args):
            calls.append(args)
            raise AssertionError("publication must not be attempted")
        with patch("pathlib.Path.is_file", return_value=False):
            with self.assertRaisesRegex(ValueError, "publication refused before write"):
                publish_lab("storage.block.powermax.path-loss",1,18110,18112,
                            "x"*40,publisher=publisher)
        self.assertEqual(calls,[])

    def test_tick_identity_is_deterministic_and_distinct(self):
        key="storage.nas.ontap-nas.quota-saturated"
        self.assertEqual(records(key,1),records(key,1))
        self.assertNotEqual(records(key,1),records(key,2))
if __name__=="__main__":
    unittest.main()
