"""Offline contracts for the fresh synthetic V2 n8n-to-GLPI proof."""
import copy
from importlib import import_module
import json
from pathlib import Path
import tempfile
import unittest

n=import_module("full-enterprise-n8n-intake")
g=import_module("full-enterprise-glpi-intake")
PIN=Path(__file__).resolve().parents[3]/".github/lab-pins/gamma-status-v2-8fd050c6.json"
RUN="RUN-0123456789ABCDEF"
DAEMON="918a5a64-954a-4c3a-a460-4cf15fc72919"

def fixture():
    p=json.loads(PIN.read_bytes())
    incident=n.event_incident(n.V2_EVENT)
    canon=dict(run_id=RUN,incident_id=incident,mode="DEMO",status="CREATED",scenario_id="N8N-SYNTHETIC-INTAKE",
               synthetic=True,tenant="synthetic-demo",execution_receipts=0,nonpending_stages=0,gates=0)
    gateway=dict(classification="V3_N8N_SYNTHETIC_INTAKE_ONLY",incident_id=incident,run_id=RUN,
                 core_status="CREATED",execution_submitted=False,action_authorized=False,production_authorized=False)
    return dict(classification="V3_FULL_ENTERPRISE_INSTALLED_N8N_INTAKE_ONLY",result="PASS",source_sha=p["source_sha"],
                receiver_daemon=DAEMON,bom_sha256=p["bom_sha256"],archive_sha256=p["content_tar_sha256"],
                executions=1,execution_receipts=0,action_authorized=False,production_authorized=False,
                canonical=canon,gateway_receipt=gateway)

class TestProjection(unittest.TestCase):
    def test_fresh_projection(self):
        row=fixture()
        before={"matches":[],"runs_total":0,"incidents_total":0}
        after={"matches":[row["canonical"]],"runs_total":1,"incidents_total":1}
        self.assertNotEqual(n.event_incident(n.V2_EVENT),n.INCIDENT)
        self.assertEqual(n.validate_result(before,after,row["gateway_receipt"],event=n.V2_EVENT),row["canonical"])
        fields=g.project_v2(row,DAEMON,RUN,PIN)
        self.assertIn(RUN,fields["content"])
        self.assertIn(row["canonical"]["incident_id"],fields["content"])
        self.assertIn("Operational decision: DENY",fields["content"])
        self.assertIn("Root cause: UNKNOWN",fields["content"])

    def test_drift(self):
        row=fixture()
        with self.assertRaises(ValueError): n.event_incident("UNREVIEWED1")
        with self.assertRaises(ValueError): g.project_v2(row,DAEMON,"RUN-FFFFFFFFFFFFFFFF",PIN)
        with self.assertRaises(ValueError): g.project_v2(row,json.loads(PIN.read_bytes())["producer_daemon_id"],RUN,PIN)
        for key,value in (("source_sha","0"*40),("executions",2),("action_authorized",True)):
            bad=copy.deepcopy(row);bad[key]=value
            with self.subTest(key=key):
                with self.assertRaises(ValueError): g.project_v2(bad,DAEMON,RUN,PIN)
        bad=copy.deepcopy(row);bad["canonical"]["incident_id"]=n.INCIDENT
        with self.assertRaises(ValueError): g.project_v2(bad,DAEMON,RUN,PIN)
        with tempfile.TemporaryDirectory() as d:
            other=Path(d)/"pins.json";other.write_bytes(PIN.read_bytes()+b"\n")
            with self.assertRaises(ValueError): g.project_v2(row,DAEMON,RUN,other)
