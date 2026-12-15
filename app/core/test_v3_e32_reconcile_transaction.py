"""Real PostgreSQL transaction tests; isolated CI database, synthetic receipts."""
import copy
import json
import os
import unittest
from unittest.mock import patch
from core import main
from core.test_v3_e32_reconcile import fixture
from core.v3_e32_reconcile import digest
from shared.db import db

BATCH = "b" * 64

class Transaction(unittest.TestCase):
    def setUp(self):
        if os.environ.get("DATABASE_URL")!="postgresql:///aiops_e32_reconcile" or os.environ.get("GITHUB_ACTIONS")!="true":
            self.fail("dedicated CI database required")
        with db() as c:
            if c.execute("select current_database()").fetchone()!=("aiops_e32_reconcile",):
                self.fail("foreign database")
            c.execute("truncate aiops.run_stage_state,aiops.command_receipts,aiops.run_events,aiops.runs,aiops.evidence,aiops.incidents cascade")
        self.prepare()

    def prepare(self, verdict="RECOVERED"):
        self.r,self.j,self.c,self.o=fixture(verdict)
        r=self.r
        with db() as c:
            c.execute("insert into aiops.incidents(incident_id,title,severity,state,opened_at,source,synthetic,payload) values(%s,'E32 CI','P1','OPEN',now(),'v3-synthetic-ingestion',true,%s)",
                      (r["incident_id"],json.dumps({"classification":"SYNTHETIC_INGESTION","batch_sha256":BATCH})))
            c.execute("insert into aiops.runs(run_id,incident_id,mode,scenario_id,status,version,idempotency_key) values(%s,%s,'DEMO','CI-INGEST','CREATED',1,%s)",(r["run_id"],r["incident_id"],"test:"+r["run_id"]))
            for stage in ("VERIFY","RECONCILE","LEARN"):
                c.execute("insert into aiops.run_stage_state(run_id,stage,state) values(%s,%s,'PENDING')",(r["run_id"],stage))
            for alias,v in self.c["original_signals"].items():
                payload={"run_id":r["run_id"],"incident_id":r["incident_id"],"resource":self.j["resource"],"signal":alias}
                v["payload_hash"]=digest(payload)
                c.execute("insert into aiops.evidence(evidence_id,source,claim,confidence,provenance,payload_hash,payload) values(%s,'v3-synthetic-ingestion','CI',1,%s,%s,%s)",(v["evidence_id"],json.dumps({"synthetic":True,"run_id":r["run_id"]}),v["payload_hash"],json.dumps(payload)))

    def persist(self,version=1,temporal=None):
        return main.persist_e32_reconciliation(self.r["run_id"],version,self.j,self.c,self.o,
            expected_batch_sha256=BATCH,expected_temporal_run_id=temporal)

    def bind_native(self, temporal):
        self.j["temporal_run_id"]=temporal
        self.o["temporal_run_id"]=temporal
        self.c["canonical_batch_sha256"]=BATCH
        self.c["joined_receipt_sha256"]=self.o["joined_receipt_sha256"]=digest(self.j)

    def test_native_temporal_pair_is_durable_and_idempotent(self):
        temporal="11111111-2222-4444-8888-111111111111"
        self.bind_native(temporal)
        receipt=self.persist(temporal=temporal)
        self.assertEqual(receipt["temporal_run_id"],temporal)
        self.assertEqual(receipt["temporal_history_sha256"],self.j["temporal_history_sha256"])
        with db() as c:
            stored,=c.execute("select payload from aiops.run_events where event_type='E32_OUTCOME_RECONCILED'").fetchone()
        self.assertEqual(stored,{k:v for k,v in receipt.items() if k!="idempotent"})
        before=self.state()
        self.assertTrue(self.persist(temporal=temporal)["idempotent"])
        self.assertEqual(self.state(),before)
        replacement="99999999-2222-4444-8888-111111111111"
        self.bind_native(replacement)
        with self.assertRaises(ValueError):
            self.persist(temporal=replacement)
        self.assertEqual(self.state(),before)

    def test_partial_or_mismatched_native_pair_does_not_write(self):
        temporal="11111111-2222-4444-8888-111111111111"
        before=self.state()
        with self.assertRaisesRegex(ValueError,"native Temporal"):
            self.persist(temporal=temporal)
        self.bind_native(temporal)
        with self.assertRaisesRegex(ValueError,"native Temporal"):
            self.persist()
        self.c["canonical_batch_sha256"]="b"*63+"c"
        with self.assertRaisesRegex(ValueError,"native Temporal"):
            self.persist(temporal=temporal)
        self.assertEqual(self.state(),before)

    def test_owner_native_pin_required_and_cannot_downgrade(self):
        temporal="11111111-2222-4444-8888-111111111111"
        foreign="99999999-2222-4444-8888-111111111111"
        before=self.state()
        self.o["temporal_run_id"]=temporal
        with self.assertRaisesRegex(ValueError,"native Temporal"):
            self.persist()
        self.assertEqual(self.state(),before)
        self.bind_native(temporal)
        del self.o["temporal_run_id"]
        with self.assertRaisesRegex(ValueError,"native Temporal"):
            self.persist(temporal=temporal)
        self.assertEqual(self.state(),before)
        self.o["temporal_run_id"]=foreign
        with self.assertRaisesRegex(ValueError,"native Temporal"):
            self.persist(temporal=temporal)
        self.assertEqual(self.state(),before)
        self.o["temporal_run_id"]=temporal
        self.assertEqual(self.persist(temporal=temporal)["status"],"RESOLVED")

    def test_native_composition_reads_core_and_commits_once(self):
        from core.v3_e32_native_reconcile import reconcile_native
        from core.v3_e32_select import ReceiptSet, Snapshot
        temporal="11111111-2222-4444-8888-111111111111"
        installation="22222222-3333-4444-8888-222222222222"
        self.bind_native(temporal)
        seen=[]
        def acquire(run, **pins):
            seen.append((run, pins))
            return Snapshot(installation, run.run_fields(), run.incident_id,
                "v3-synthetic-ingestion", True, run.incident_payload(),
                (ReceiptSet(self.j,self.c,self.o),))
        opts=dict(installation_id=installation,source_sha=self.j["source_sha"],
                  temporal_run_id=temporal)
        confirm=lambda run, **pins: True
        before=self.state()
        with self.assertRaisesRegex(ValueError,"provider unavailable"):
            reconcile_native(self.r["run_id"],self.r["incident_id"],**opts)
        self.assertEqual(self.state(),before)
        self.o["temporal_run_id"]="99999999-2222-4444-8888-111111111111"
        with self.assertRaisesRegex(ValueError,"native receipt binding"):
            reconcile_native(self.r["run_id"],self.r["incident_id"],acquire_snapshot=acquire,confirm_runtime=confirm,**opts)
        self.assertEqual(self.state(),before)
        self.o["temporal_run_id"]=temporal
        seen.clear()
        result=reconcile_native(self.r["run_id"],self.r["incident_id"],acquire_snapshot=acquire,confirm_runtime=confirm,**opts)
        self.assertEqual(len(seen),1)
        self.assertEqual(seen[0][0].batch_sha256,BATCH)
        self.assertEqual(seen[0][1],opts)
        self.assertEqual(result["status"],"RESOLVED")
        self.assertEqual(result["temporal_run_id"],temporal)
        after=self.state()
        self.assertEqual(after,(("RESOLVED",4),3,2,{"VERIFY":"PENDING","RECONCILE":"PASS","LEARN":"PENDING"}))
        with self.assertRaises(ValueError):
            reconcile_native(self.r["run_id"],self.r["incident_id"],acquire_snapshot=acquire,confirm_runtime=confirm,**opts)
        self.assertEqual(len(seen),1)
        self.assertEqual(self.state(),after)

    def test_native_runtime_confirmation_fails_closed_after_acquisition(self):
        from core.v3_e32_native_reconcile import reconcile_native
        from core.v3_e32_select import ReceiptSet, Snapshot
        temporal="11111111-2222-4444-8888-111111111111"
        installation="22222222-3333-4444-8888-222222222222"
        self.bind_native(temporal)
        opts=dict(installation_id=installation,source_sha=self.j["source_sha"],
                  temporal_run_id=temporal)
        seen=[]
        def acquire(run, **pins):
            self.assertEqual(pins,opts)
            seen.append("acquire")
            return Snapshot(installation, run.run_fields(), run.incident_id,
                "v3-synthetic-ingestion", True, run.incident_payload(),
                (ReceiptSet(self.j,self.c,self.o),))
        def invoke(confirmation):
            return reconcile_native(self.r["run_id"],self.r["incident_id"],
                acquire_snapshot=acquire,confirm_runtime=confirmation,**opts)
        before=self.state()
        with patch.object(main,"persist_e32_reconciliation", wraps=main.persist_e32_reconciliation) as writer:
            with self.assertRaisesRegex(ValueError,"confirmation unavailable"):
                invoke(None)
            self.assertEqual(seen,[])
            for value in (False,None,1,{"result":"PASS"}):
                seen.clear()
                def confirm(run, **pins):
                    self.assertEqual(pins,opts)
                    self.assertEqual(run.run_id,self.r["run_id"])
                    seen.append("confirm")
                    return value
                with self.subTest(value=value), self.assertRaisesRegex(ValueError,"no longer confirmed"):
                    invoke(confirm)
                self.assertEqual(seen,["acquire","confirm"])
                self.assertEqual(self.state(),before)
            seen.clear()
            def unavailable(run, **pins):
                seen.append("confirm")
                raise TimeoutError("runtime unavailable")
            with self.assertRaises(TimeoutError):
                invoke(unavailable)
            self.assertEqual(seen,["acquire","confirm"])
            writer.assert_not_called()
            self.assertEqual(self.state(),before)
            seen.clear()
            def verified(run, **pins):
                self.assertEqual(pins,opts)
                seen.append("confirm")
                self.assertEqual(self.state(),before)
                return True
            result=invoke(verified)
            self.assertEqual(seen,["acquire","confirm"])
            writer.assert_called_once()
            self.assertEqual(result["status"],"RESOLVED")
            self.assertEqual(self.state(),(("RESOLVED",4),3,2,{"VERIFY":"PENDING","RECONCILE":"PASS","LEARN":"PENDING"}))

    def state(self):
        with db() as c:
            return (c.execute("select status,version from aiops.runs where run_id=%s",(self.r["run_id"],)).fetchone(),
                    c.execute("select count(*) from aiops.run_events").fetchone()[0],
                    c.execute("select count(*) from aiops.command_receipts").fetchone()[0],
                    dict(c.execute("select stage,state from aiops.run_stage_state").fetchall()))

    def test_recovered_and_exact_retry(self):
        out=self.persist();self.assertEqual(out["status"],"RESOLVED")
        expected=(("RESOLVED",4),3,2,{"VERIFY":"PENDING","RECONCILE":"PASS","LEARN":"PENDING"})
        self.assertEqual(self.state(),expected)
        self.assertTrue(self.persist()["idempotent"])
        self.assertEqual(self.state(),expected)
        self.o["extra"]="different"
        with self.assertRaises(ValueError):self.persist()
        self.assertEqual(self.state(),expected)

    def test_nonrecovered(self):
        self.j["component_verdict"]=self.c["component_verdict"]=self.o["component_verdict"]="NOT_RECOVERED"
        self.j["probe_successes"]["after"]=self.o["probe_successes"]["after"]=0
        self.c["joined_receipt_sha256"]=self.o["joined_receipt_sha256"]=digest(self.j)
        self.assertEqual(self.persist()["status"],"BLOCKED")
        self.assertEqual(self.state(),(("BLOCKED",4),3,2,{"VERIFY":"PENDING","RECONCILE":"BLOCKED","LEARN":"PENDING"}))

    def test_missing_evidence(self):
        with db() as c:c.execute("delete from aiops.evidence")
        before=self.state()
        with self.assertRaises(ValueError):self.persist()
        self.assertEqual(self.state(),before)

    def test_wrong_version(self):
        before=self.state()
        with self.assertRaises(ValueError):self.persist(2)
        self.assertEqual(self.state(),before)

    def test_nonsynthetic_incident(self):
        with db() as c:c.execute("update aiops.incidents set synthetic=false")
        before=self.state()
        with self.assertRaises(ValueError):self.persist()
        self.assertEqual(self.state(),before)

    def test_foreign_incident_source_leaves_no_writes(self):
        with db() as c:c.execute("update aiops.incidents set source='n8n-lab'")
        before=self.state()
        with self.assertRaisesRegex(ValueError,"canonical E32 source"):self.persist()
        self.assertEqual(self.state(),before)

    def test_batch_drift_refused_even_on_exact_retry(self):
        self.persist()
        before=self.state()
        with db() as c:
            c.execute("update aiops.incidents set payload=%s",
                      (json.dumps({"classification":"SYNTHETIC_INGESTION","batch_sha256":"a"*64}),))
        with self.assertRaisesRegex(ValueError,"batch changed"):self.persist()
        self.assertEqual(self.state(),before)

    def test_rollback_after_start(self):
        original=main.apply_run_command
        def fail_final(c,rid,x):
            if x.command=="RESOLVE":raise RuntimeError("injected final command failure")
            return original(c,rid,x)
        before=self.state()
        with patch.object(main,"apply_run_command",side_effect=fail_final):
            with self.assertRaises(RuntimeError):self.persist()
        self.assertEqual(self.state(),before)

if __name__=="__main__":
    unittest.main()
