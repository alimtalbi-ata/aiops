"""Actual normalizer/correlation and archive contract; Core transport mocked only."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from lab_enterprise_component_proxies import KINDS, campaign
from enterprise_proxy_archive import archive_rows, read_archive, normalized, project, publish, ROOTS, canonical
from ingestion_demo import ingest


class EnterpriseProxyArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = [campaign(k,recover=r) for k in KINDS for r in (True,False)]

    def test_lossless_normalized_replay(self):
        for receipt in self.cases:
            rows,proof=normalized(receipt)
            self.assertEqual(len(rows),4)
            self.assertTrue(all(len(r["enterprise"]["message"])<=256 for r in rows))
            incident=ingest(rows)["incidents"][0]
            self.assertEqual(ingest(rows[::-1]+[rows[0]])["incidents"],[incident])
            self.assertEqual(proof["projection"],project(receipt))
            self.assertEqual(proof["component_verdict"],receipt["component_verdict"])
            self.assertEqual(proof["relationship"],"RELATED_PROXY_NOT_EQUIVALENT")
            for key in ("production_authorized","action_authorized","worker_action_verified","learn_eligible","causality_established"):
                self.assertIs(proof[key],False)

    def test_mixed_and_missing_archive_rejected(self):
        for receipt in self.cases:
            rows=archive_rows(receipt)
            inc=ingest(rows)["incidents"][0]
            sig=inc["evidence"];root=inc["resource"]
            for bad in (sig[:3],sig+[sig[0]],sig[:3]+[sig[0]]):
                with self.assertRaises(ValueError):
                    read_archive(bad,root)
            other=next(k for k in ROOTS.values() if k!=root)
            with self.assertRaises(ValueError):
                read_archive(sig,other)
            for i,othercase in enumerate(self.cases):
                if othercase["incident_type"]==receipt["incident_type"] and othercase["target_id"]!=receipt["target_id"]:
                    foreign=ingest(archive_rows(othercase))["incidents"][0]["evidence"]
                    with self.assertRaises(ValueError):
                        read_archive(sig[:3]+foreign[3:],root)

    def test_mutated_phase_and_stamp(self):
        for receipt in self.cases:
            inc=ingest(archive_rows(receipt))["incidents"][0]
            for field in ("sample","stamp","source","id"):
                sig=deepcopy(inc["evidence"])
                row=sig[0]
                if field=="sample":
                    data=json.loads(row["enterprise"]["message"])
                    data["s"][0][1]+=1
                    row["enterprise"]["message"]=canonical(data)
                elif field=="stamp":
                    row["enterprise"]["occurred_at"]="2026-01-01T00:00:00Z"
                elif field=="source":row["source"]="event:foreign"
                else:row["event_id"]="foreign"
                with self.assertRaises(ValueError):
                    read_archive(sig,inc["resource"])

    def test_authority_and_measurement_mutations(self):
        for receipt in self.cases:
            for field,value in (("worker_executions",1),("production_authorized",True),
                ("ai_inference",True),("root_cause","PROVEN"),("policy_admissions",True),
                ("component_verdict","FORGED")):
                bad=deepcopy(receipt);bad[field]=value
                with self.assertRaises(ValueError):archive_rows(bad)
            bad=deepcopy(receipt);bad["baseline"]["samples"][0]["elapsed_ns"]+=1
            with self.assertRaises(ValueError):archive_rows(bad)

    def test_existing_core_publication_interface(self):
        receipt=self.cases[0]
        rows,proof=normalized(receipt)
        response={"production_authorized":False,"stored_evidence":[{"id":i} for i in range(4)],
                  "core":{"run":{"run_id":"RUN-0000000000000001","incident_id":"INC-CI-INGEST-"+"a"*32,"mode":"DEMO"}}}
        with patch("core_ingest.create_and_persist",return_value=response) as call:
            result=publish(receipt,12345,"dummy",12346)
        call.assert_called_once_with(rows,12345,"dummy",12346)
        self.assertEqual(result["core_run_id"],response["core"]["run"]["run_id"])
        self.assertNotEqual(result["core_run_id"],proof["projection"]["local_run"])
        self.assertEqual(result["operational_decision"],"DENY")
        with patch("core_ingest.create_and_persist",return_value=dict(response,production_authorized=True)):
            with self.assertRaises(ValueError):publish(receipt,12345,"dummy",12346)


if __name__=="__main__":
    unittest.main()
