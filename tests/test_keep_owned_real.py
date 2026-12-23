import os
import json
from pathlib import Path
import unittest
import uuid
from keep_replay import normalize_native_delivery
from keep_owned_publication import publish_keep_lab
from core.v3_e17_lab_ownership import read_tenant
from core_read import read_catalog, read_run
from core_ingest import read_ingestion_evidence

class KeepRealPublication(unittest.TestCase):
    def test_multisource_replay(self):
        self.assertEqual(os.getenv("GITHUB_ACTIONS"),"true")
        self.assertEqual(os.getenv("DATABASE_URL"),"postgresql:///aiops_e17_grants")
        deliveries=[]
        replay=[]
        payloads=json.loads((Path(os.environ["RUNNER_TEMP"])/"keep-dtos.json").read_text())
        self.assertEqual(set(payloads),{"prometheus","grafana","zabbix"})
        for instance,payload in payloads.items():
            self.assertEqual(payload["first"]["status"],"firing")
            scope=dict(
                tenant="ACME",instance=instance,ci="NODE-CI-ROOT",
                domain="storage",delivery_id=uuid.uuid4().hex,
                at="2026-12-23T12:00:00Z")
            envelope,evidence=normalize_native_delivery(payload["native"],payload["first"],**scope)
            again,again_evidence=normalize_native_delivery(payload["native"],payload["second"],**scope)
            self.assertEqual((envelope,evidence),(again,again_evidence))
            deliveries.append((envelope,evidence,instance))
            replay.append((again,again_evidence,instance))
        kwargs=dict(tenant="ACME",core_port=1810,token=os.environ["AIOPS_INTERNAL_TOKEN"],evidence_port=1815)
        result=publish_keep_lab(deliveries,**kwargs)
        run=result["core"]["run"]
        self.assertEqual(read_tenant(run["incident_id"],run["run_id"]),"ACME")
        self.assertEqual(len(result["stored_evidence"]),3)
        self.assertFalse(result["production_authorized"])
        canonical=read_run(1810,kwargs["token"],run["run_id"])
        self.assertEqual(canonical["run"],run)
        self.assertFalse(canonical["production_authorized"])
        catalog=read_catalog(1810,kwargs["token"])
        matches=[item for item in catalog["items"] if item["run_id"]==run["run_id"]]
        self.assertEqual(len(matches),1)
        self.assertEqual(matches[0]["incident_id"],run["incident_id"])
        self.assertEqual(matches[0]["mode"],"DEMO")
        self.assertEqual(catalog["operational_decision"],"DENY")
        self.assertEqual(publish_keep_lab(replay,**kwargs),result)
        observed=read_ingestion_evidence(1815,run,result["correlation"]["incidents"][0],result["stored_evidence"])
        self.assertEqual(len(observed),3)
        self.assertEqual({x["evidence_id"] for x in observed},{x["evidence_id"] for x in result["stored_evidence"]})
        after=read_catalog(1810,kwargs["token"])
        self.assertEqual(sum(x["run_id"]==run["run_id"] for x in after["items"]),1)
        with self.assertRaises(PermissionError):
            publish_keep_lab(deliveries,**dict(kwargs,tenant="OTHER"))

        (Path(os.environ["RUNNER_TEMP"])/"keep-run-id").write_text(run["run_id"])
