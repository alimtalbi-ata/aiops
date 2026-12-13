import copy
import importlib
import json
import unittest
import full_enterprise_glpi_readback as v
from oci_transport import digest

D = "d7cd8f97-f734-409d-b550-6b6b33f4a9e0"
RUN = "RUN-" + "A" * 16
INC = "INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1"

def fixture():
    mark = dict(source_sha=v.SOURCE, receiver_daemon=D, bom_sha256=v.BOM,
                archive_sha256=v.ARCHIVE, result="PASS", action_authorized=False, production_authorized=False)
    intake = dict(mark, classification="V3_FULL_ENTERPRISE_INSTALLED_N8N_INTAKE_ONLY",
                  family="VCENTER_API_DOWN", workflow_id="V3N8NWORKFLOW001", runtime_qualified=False,
                  executions=1, execution_receipts=0,
                  canonical=dict(run_id=RUN,incident_id=INC,mode="DEMO",status="CREATED",
                    scenario_id="N8N-SYNTHETIC-INTAKE",synthetic=True,tenant="synthetic-demo",
                    execution_receipts=0,nonpending_stages=0,gates=0),
                  gateway_receipt=dict(classification="V3_N8N_SYNTHETIC_INTAKE_ONLY",
                    incident_id=INC,run_id=RUN,core_status="CREATED",execution_submitted=False,
                    action_authorized=False,production_authorized=False))
    before = dict.fromkeys(v.METRICS, 0)
    after = before | {v.TOTAL: 1}
    obs = dict(mark, classification="V3_FULL_ENTERPRISE_INSTALLED_INTAKE_METRIC_READBACK_ONLY",
               run_id=RUN, incident_id=INC, aggregation_only=True, metric_comparisons=8,
               sql_before=before,sql_after=after, metrics={k:dict(prometheus=x,grafana=x) for k,x in after.items()})
    return intake, obs

def raw(x):
    return json.dumps(x, sort_keys=True).encode()

def joined(i, o):
    return raw(i), raw(o | {"intake_receipt_sha256":digest(raw(i))})

class ConvergedProjection(unittest.TestCase):
    def test_build_only_a_draft_from_same_run(self):
        i,o = fixture()
        draft = v.preview(*joined(i,o), D)
        self.assertIn(RUN,draft["draft"]["name"])
        self.assertIn("Operational decision: DENY",draft["draft"]["content"])
        self.assertFalse(draft["ticket_created"])

    def test_refuse_mutated_joins(self):
        i,o = fixture()
        for key,value in (("run_id","RUN-"+"B"*16),("incident_id","other"),
                          ("source_sha","other"),("receiver_daemon","other"),
                          ("bom_sha256","other"),("archive_sha256","other"),
                          ("action_authorized",True),("aggregation_only",False)):
            with self.subTest(key=key),self.assertRaises(ValueError):
                v.preview(*joined(i,o | {key:value}), D)
        with self.assertRaises(ValueError):
            v.preview(raw(i),raw(o | {"intake_receipt_sha256": "wrong"}),D)

    def test_refuse_false_counts_and_worker(self):
        i,o = fixture()
        wrong = copy.deepcopy(o)
        wrong["metrics"][v.TOTAL]["grafana"] = 2
        with self.assertRaises(ValueError):
            v.preview(*joined(i,wrong),D)
        with self.assertRaises(ValueError):
            v.preview(*joined(i | {"execution_receipts":1},o),D)

    def test_refuse_producer_and_keep_legacy_closed(self):
        i,o = fixture()
        with self.assertRaises(ValueError):
            v.preview(*joined(i,o),v.PRODUCER_DAEMON)
        legacy = importlib.import_module("full-enterprise-glpi-intake")
        with self.assertRaises(ValueError):
            legacy.project(i,D,v.BOM,v.ARCHIVE)

if __name__ == "__main__":
    unittest.main()
