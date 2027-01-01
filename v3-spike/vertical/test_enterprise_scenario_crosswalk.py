import unittest
from enterprise_catalog_v2 import BY_ID
from enterprise_scenario_crosswalk import scenario_crosswalk, LINKS
from enterprise_incident_portfolio import get_enterprise_incident

class CrosswalkTests(unittest.TestCase):
    def test_complete(self):
        rows=scenario_crosswalk()
        self.assertEqual(len(rows),len(BY_ID))
        self.assertEqual({r["scenario_id"] for r in rows},set(BY_ID))
        self.assertEqual(sum(r["incident_type"] is not None for r in rows),len(LINKS))
    def test_versioned_datacenter_crosswalk(self):
        from enterprise_catalog_v2 import VERSION
        from enterprise_datacenter_scenarios import VERSION as DC_VERSION,BY_ID as DC_BY_ID,definitions
        from enterprise_scenario_crosswalk import campaign_crosswalk
        all_rows=campaign_crosswalk()
        self.assertEqual(set(all_rows),{VERSION,DC_VERSION})
        self.assertEqual(all_rows[VERSION],scenario_crosswalk())
        self.assertEqual(len(all_rows[DC_VERSION]),27)
        self.assertEqual({r["scenario_id"] for r in all_rows[DC_VERSION]},set(DC_BY_ID))
        expected={r["scenario_id"]:r["related_incident_type"] for r in definitions()["items"]}
        for row in all_rows[DC_VERSION]:
            self.assertEqual(row["incident_type"],expected[row["scenario_id"]])
            self.assertEqual(row["relationship"],"RELATED_NOT_EQUIVALENT")
            self.assertEqual(get_enterprise_incident(row["incident_type"])["signal"],DC_BY_ID[row["scenario_id"]][3])
            self.assertEqual(row["classification"],"MODEL_GENERATED")
            self.assertIs(row["action_authorized"],False)
            self.assertIs(row["production_authorized"],False)
            self.assertEqual(row["operational_decision"],"DENY")
        with self.assertRaises(ValueError):scenario_crosswalk("UNKNOWN_CAMPAIGN")
        all_rows[DC_VERSION][0]["action_authorized"]=True
        self.assertFalse(campaign_crosswalk()[DC_VERSION][0]["action_authorized"])

    def test_new_modeled_types_have_no_action_mapping(self):
        from incident_adapter_contract import INCIDENT_TYPES,KNOWN_LAB_CANDIDATES
        expected=["REGISTRY_PULL_FAILURE","TLS_EXPIRY","CACHE_EVICTION","BACKUP_FAILURE","CACHE_CONNECTION_FAILURE","BROKER_CONSUMER_FAILURE","DNS_HIGH_LATENCY","POD_MEMORY_PRESSURE"]
        for ident in expected:
            row=get_enterprise_incident(ident)
            self.assertEqual(LINKS[ident],ident)
            self.assertEqual(row["signal"],BY_ID[ident][3])
            self.assertEqual(row["maturity"],"PLANNED")
            self.assertIsNone(row["candidate"])
            self.assertIn(ident,INCIDENT_TYPES)
            self.assertNotIn(ident,KNOWN_LAB_CANDIDATES)
        self.assertEqual(set(LINKS),set(BY_ID))

    def test_authority(self):
        for r in scenario_crosswalk():
            self.assertFalse(r["action_authorized"])
            self.assertFalse(r["production_authorized"])
            self.assertEqual(r["operational_decision"],"DENY")
            self.assertEqual(r["classification"],"MODEL_GENERATED")
            if r["incident_type"]:
                get_enterprise_incident(r["incident_type"])
                self.assertEqual(r["relationship"],"RELATED_NOT_EQUIVALENT")
            else:
                self.assertEqual(r["relationship"],"UNMAPPED")


    def test_persisted_modeled_windows(self):
        from copy import deepcopy
        from enterprise_catalog_v2 import batch
        from enterprise_scenario_crosswalk import bind_modeled_timeline
        from enterprise_context import digest
        def timeline(ident,tick):
            records=batch(ident,tick,"2026-01-01T10:00:00Z")
            return [{"source":r["kind"]+":"+r["source"],"resource":r["resource"],
                     "event_id":r["id"],"evidence_id":"E-"+r["id"],"payload_hash":digest(r),
                     **r["enterprise"]} for r in records]
        for ident in BY_ID:
            rows=timeline(ident,1)
            fn=lambda x:bind_modeled_timeline(x,run_id="RUN-TEST",incident_id="INC-TEST",root=rows[0]["resource"])
            full=fn(rows)[0]
            self.assertEqual(full["state"],"COMPLETE_MODELED_WINDOW")
            self.assertEqual(full["related_incident_type"],LINKS.get(ident))
            self.assertEqual(full["binding_sha256"],digest({k:v for k,v in full.items() if k!="binding_sha256"}))
            self.assertEqual(fn(list(reversed(rows))),[full])
            self.assertEqual(len(full["phases"]),4)
            self.assertIs(full["measurement_performed"],False)
            self.assertIs(full["action_authorized"],False)
            self.assertIsNone(full["worker_submission"])
            partial=fn(rows[1:])[0]
            self.assertEqual(partial["state"],"INCOMPLETE")
            self.assertEqual(partial["missing_phases"],["baseline"])
            self.assertNotIn("baseline",[p["phase"] for p in partial["phases"]])
            self.assertEqual(len(fn(rows+timeline(ident,2))),2)
            for mutation in (lambda r:r[0].update(source="metric:foreign"),
                             lambda r:r[0].update(occurred_at="2026-01-01T09:00:00Z"),
                             lambda r:r[0].update(asset_id="NODE-CI-ENT-FOREIGN"),
                             lambda r:r[0].update(measurement={}),
                             lambda r:r[0]["scenario"].update(value=True)):
                bad=deepcopy(rows);mutation(bad)
                with self.assertRaises(ValueError):fn(bad)
            with self.assertRaises(ValueError):fn(rows+[deepcopy(rows[0])])
        self.assertEqual(bind_modeled_timeline([],run_id="R",incident_id="I",root="ROOT"),[])
