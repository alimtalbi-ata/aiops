import os
import unittest
import uuid
from keep_adapter import normalize_with_evidence
from keep_owned_publication import publish_keep_lab
from core.v3_e17_lab_ownership import read_tenant

class KeepRealPublication(unittest.TestCase):
    def test_multisource_replay(self):
        self.assertEqual(os.getenv("GITHUB_ACTIONS"),"true")
        self.assertEqual(os.getenv("DATABASE_URL"),"postgresql:///aiops_e17_grants")
        deliveries=[]
        for instance in ("prometheus","grafana","zabbix"):
            envelope,evidence=normalize_with_evidence(
                {"name":"DiskPressure","status":"firing","severity":"critical"},
                tenant="ACME",instance=instance,ci="NODE-CI-ROOT",
                domain="storage",delivery_id=uuid.uuid4().hex,
                at="2026-12-23T12:00:00Z")
            deliveries.append((envelope,evidence,instance))
        kwargs=dict(tenant="ACME",core_port=1810,token=os.environ["AIOPS_INTERNAL_TOKEN"],evidence_port=1815)
        result=publish_keep_lab(deliveries,**kwargs)
        run=result["core"]["run"]
        self.assertEqual(read_tenant(run["incident_id"],run["run_id"]),"ACME")
        self.assertEqual(len(result["stored_evidence"]),3)
        self.assertFalse(result["production_authorized"])
        self.assertEqual(publish_keep_lab(deliveries,**kwargs),result)
        with self.assertRaises(PermissionError):
            publish_keep_lab(deliveries,**dict(kwargs,tenant="OTHER"))
