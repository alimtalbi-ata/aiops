"""Synthetic schema-only checks of the offline console boundary; no runtime claim."""
import copy
import hashlib
import importlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

projection=importlib.import_module("e32-negative-demo-projection")
exporter=importlib.import_module("e32-negative-console-export")
P=projection
RID="RUN-"+"A"*16
BATCH="a"*64
INC="INC-CI-INGEST-"+BATCH[:32]
PIN="11111111-2222-4444-8888-111111111111"

def receipts():
    common=dict(source_sha=P.SOURCE,production_authorized=False)
    identity=dict(run_id=RID,incident_id=INC,review_id="review-fixture",target_id="target-fixture",
                  resource="NODE-CI-CACHE",plan_sha256="b"*64,action_sha256="c"*64,
                  verify_record_sha256="d"*64,component_verdict="NOT_RECOVERED")
    cold=dict(common,classification="V3_ENTERPRISE_CONSOLE_COLD_RECEIVER",result="PASS",
              images=17,containers=13,producer_run=P.PRODUCER,bom_sha256=P.BOM,archive_sha256=P.ARCHIVE,
              receiver_daemon="receiver-fixture",producer_daemon="producer-fixture",product_build=False,
              product_source_checkout=False,business_campaign_executed=False)
    claim=dict(common,classification="E32_SIGNED_CACHE_RECIPE_CLAIMED",producer_run=P.PRODUCER,
               receiver_daemon=cold["receiver_daemon"],expected_verdict="NOT_RECOVERED")
    j=dict(common,**identity,classification="E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY",
           temporal_run_id=PIN,temporal_history_sha256="e"*64,policy_readback_sha256="f"*64,
           admission_id="LAB-"+"a"*32,probe_successes=dict(baseline=5,incident=0,after=0),learn_eligible=False)
    signals={"O00"+str(i):dict(evidence_id="EVD-fixture-"+str(i),payload_hash=str(i)*64) for i in range(1,4)}
    c=dict(common,**identity,classification="E32_CACHE_ORIGINAL_SIGNALS_READBACK_ONLY",
           original_signals=signals,joined_receipt_sha256=P.digest(j),incident_type="CACHE_CONNECTION_FAILURE",
           operational_decision="DENY",post_action_evidence_created=False,learn_eligible=False)
    r=dict(common,classification="E32_CORE_RECONCILIATION_RECORDED",run_id=RID,incident_id=INC,
           temporal_run_id=PIN,component_verdict="NOT_RECOVERED",status="BLOCKED",expected_version=1,
           final_version=4,canonical_batch_sha256=BATCH,temporal_history_sha256=j["temporal_history_sha256"],
           verify_record_sha256=j["verify_record_sha256"],joined_receipt_sha256=P.digest(j),
           canonical_receipt_sha256=P.digest(dict(c,canonical_batch_sha256=BATCH)),
           original_evidence_ids=sorted(s["evidence_id"] for s in signals.values()),
           idempotent=False,reconciliation_only=True,action_authorized=False,learn_eligible=False)
    v=dict(common,classification="E32_CORE_TERMINAL_API_READBACK_ONLY",run_id=RID,incident_id=INC,
           temporal_run_id=PIN,component_verdict="NOT_RECOVERED",status="BLOCKED",reconcile_stage="BLOCKED",
           version=4,joined_receipt_sha256=P.digest(j),original_evidence_ids=r["original_evidence_ids"],
           learn_eligible=False)
    return dict(zip(P.NAMES,(cold,claim,j,c,r,v)))

class ConsoleExport(unittest.TestCase):
    def archive(self, root, docs):
        path=root/"fixture.zip"
        with zipfile.ZipFile(path,"w") as z:
            for name,obj in docs.items(): z.writestr(name,json.dumps(obj))
        return path,"sha256:"+hashlib.sha256(path.read_bytes()).hexdigest()

    def test_exact_common_dossier_and_historical_metrics(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); path,sha=self.archive(root,receipts())
            out=root/"output"; obj=exporter.export(path,out,sha)
            self.assertEqual(set(x.name for x in out.iterdir()),{
                "gamma-case.json","console-dossier.json","receipt.json","historical-batches.om"})
            gamma=json.loads((out/"gamma-case.json").read_text())
            receipt=json.loads((out/"receipt.json").read_text())
            self.assertEqual(obj["glpi"]["content"],obj["mattermost"]["text"])
            for view in (obj,receipt,obj["n8n"],gamma["case"]):
                self.assertEqual((view["run_id"],view["incident_id"],view["temporal_run_id"],view["core_status"]),
                                 (RID,INC,PIN,"BLOCKED"))
            self.assertFalse(obj["n8n"]["notification_authorized"])
            self.assertFalse(gamma["live_runtime_bound"])
            renderer=importlib.import_module('e32-negative-gamma-archive')
            html=renderer.render(path,sha)
            for marker in ('ARCHIVE ONLY',RID,INC,PIN,'NOT_RECOVERED','BLOCKED','Operational DENY'):
                self.assertIn(marker,html)
            self.assertNotIn('<script',html)
            self.assertNotIn('<button',html)
            self.assertEqual(html.count('<meter '),3)
            self.assertIn("Core terminal state: BLOCKED",obj["glpi"]["content"])
            data=(out/"historical-batches.om").read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(),receipt["openmetrics_sha256"])
            samples=[l for l in data.decode().splitlines() if not l.startswith("#")]
            self.assertEqual([int(l.rsplit(" ",1)[1]) for l in samples],[5,0,0])
            self.assertTrue(all('scope="historical_lab"' in l for l in samples))
            self.assertEqual(receipt["timestamp_semantics"],"NOT_EXPORTED_NO_ORIGINAL_TIMESTAMP")
            with self.assertRaises(FileExistsError): exporter.export(path,out,sha)

    def test_incomplete_or_inconsistent_receipts_never_export(self):
        for mutation in ("missing","terminal","pin","samples","batch","learn","sha"):
            with self.subTest(mutation=mutation),tempfile.TemporaryDirectory() as d:
                root=Path(d); docs=receipts()
                if mutation=="missing": del docs[P.NAMES[-1]]
                elif mutation=="terminal": docs[P.NAMES[-1]]["status"]="RESOLVED"
                elif mutation=="pin": docs[P.NAMES[-1]]["temporal_run_id"]="22222222-3333-4444-8888-111111111111"
                elif mutation=="samples": docs[P.NAMES[2]]["probe_successes"]["after"]=5
                elif mutation=="batch": docs[P.NAMES[4]]["canonical_receipt_sha256"]="0"*64
                elif mutation=="learn": docs[P.NAMES[-1]]["learn_eligible"]=True
                path,sha=self.archive(root,docs)
                if mutation=="sha":sha="sha256:"+"0"*64
                out=root/"output"
                with self.assertRaises(ValueError):exporter.export(path,out,sha)
                self.assertFalse(out.exists())

if __name__=="__main__":unittest.main()
