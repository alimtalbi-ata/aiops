import io
import json
from contextlib import redirect_stdout
from unittest.mock import patch
import unittest
import tempfile

import dgx_gamma_trial as lab
from enterprise_context import Graph, P, ROOT, CHILD, digest
from enterprise_correlation import preview
from enterprise_historical_correlation import historical_preview
from ingestion_demo import ingest


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.graph = Graph({"nodes": [{"node_id": key, "type": kind, "name": key, "site": "PAR"}
            for key, kind in [(ROOT,"service"), (CHILD,"service"), (P+"COMPANY","enterprise"),
                              (P+"STORAGE-PAR","storage"), (P+"DB-PAY","database"),
                              (P+"APP-PAY","application")]],
            "edges": [{"source_id": P+a, "target_id": P+b, "relation_type": "requires"}
                      for a,b in [("DB-PAY","STORAGE-PAR"), ("APP-PAY","DB-PAY")]]})
        self.records = {}
        self.enterContext(patch.dict("os.environ", {"AIOPS_V3_GAMMA_"+key:"1"
            for key in ["CONTAINER_LAB", "DGX_LAB", "DGX_FALLBACK_LAB"]}))
        self.enterContext(patch.object(lab, "api", self.api))
        self.enterContext(redirect_stdout(io.StringIO()))
        root = self.enterContext(tempfile.TemporaryDirectory())
        providers = {r: {"endpoint":lab.DGX_ENDPOINT,"model":lab.DGX_MODEL} for r in ("analyst","critic")}
        self.runtime = lab.AdvisoryRuntime(lab.EnterpriseClock(root), providers)

    def api(self, path, payload=None):
        self.assertLessEqual(len(json.dumps(payload,separators=(",",":"))),4096)
        if path == "incident-catalog":
            return dict(classification="SYNTHETIC_GAMMA_INCIDENT_CATALOG", production_authorized=False,
                        operational_decision="DENY", truncated=False, items=[x[0]["run"] for x in self.records.values()])
        if path.endswith("/preview"):
            return preview(payload["records"], self.graph, 120)
        if path == "ingest/create":
            incident = ingest(payload)["incidents"][0]
            rid = "RUN-" + str(len(self.records)+1)*16
            run = dict(run_id=rid, mode="DEMO", incident_id="INC-CI-INGEST-"+digest(incident)[:32])
            refs = [dict(evidence_id=signal["event_id"], payload_hash=digest(signal), signal=signal)
                    for signal in incident["evidence"]]
            self.records[rid] = ({"run":run},dict(run_id=rid,root=incident["resource"],
                classification="SYNTHETIC_LAB_CONTEXT",production_authorized=False,
                evidence=refs,verified_signals=refs))
            return dict(core={"run":run},stored_evidence=refs,production_authorized=False)
        self.assertTrue(path.endswith("/historical"))
        return historical_preview(payload["run_ids"], 120, self.graph, self.records.__getitem__)

    def test_no_implicit_creation(self):
        with self.assertRaisesRegex(ValueError,"publish"):
            lab.trial(self.runtime,False)
        self.assertFalse(self.records)

    def test_review_and_reuse(self):
        def answer(request, timeout):
            body = json.loads(request.data)
            data = json.loads(body["messages"][1]["content"])
            candidate = data["candidates"][0]
            verdict = "CHALLENGE_CANDIDATE" if "review_task" in data else "SELECT_CANDIDATE"
            content = dict(candidate_id=candidate["candidate_id"], evidence_ids=candidate["evidence_ids"],
                           reference_reviews={}, verdict=verdict)
            return io.BytesIO(json.dumps(dict(model=body["model"],choices=[dict(
                finish_reason="stop",message=dict(content=json.dumps(content)))])).encode())
        with patch("rag_model_advisory.build_opener") as opener:
            opener.return_value.open.side_effect = answer
            lab.trial(self.runtime,True)
            lab.trial(self.runtime,False)
            self.assertEqual(len(self.records),2)
            self.assertEqual(opener.return_value.open.call_count,4)
