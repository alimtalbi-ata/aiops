"""One integrated native E32 readback -> Core transaction, isolated CI only.

SQLite/loopback and PostgreSQL are real; Temporal SDK handle and Evidence
projection are fixtures; actual history validation is exercised. No deployed service or installation attestation.
"""
import json
import os
import unittest
from unittest.mock import patch, AsyncMock

from dependency_cache_native_snapshot import reconcile_completed_cache
from dependency_cache_owner_attempts import CacheOwnerAttempts
from dependency_cache_temporal_readback import temporal_history_proof
from test_dependency_cache_temporal_readback import NativeTemporalReadback
from dependency_component_archive import digest
from shared.db import db
from test_dependency_cache_native_snapshot import NativeSnapshotTest, INSTALL, PIN


class NativeCoreTest(unittest.TestCase):
    setUp = NativeSnapshotTest.setUp
    complete = NativeSnapshotTest.complete
    receipts = NativeSnapshotTest.receipts
    prepare = NativeSnapshotTest.prepare
    live = NativeSnapshotTest.live

    def seed(self):
        if (os.environ.get("DATABASE_URL") != "postgresql:///aiops_e32_reconcile"
                or os.environ.get("GITHUB_ACTIONS") != "true"):
            self.fail("dedicated CI database required")
        run = self.run_context
        refs = {}
        with db() as c:
            self.assertEqual(c.execute("select current_database()").fetchone(),
                             ("aiops_e32_reconcile",))
            c.execute("truncate aiops.run_stage_state,aiops.command_receipts,aiops.run_events,aiops.runs,aiops.evidence,aiops.incidents cascade")
            c.execute("insert into aiops.incidents(incident_id,title,severity,state,opened_at,source,synthetic,payload) values(%s,'E32 CI','P1','OPEN',now(),'v3-synthetic-ingestion',true,%s)",
                      (run.incident_id,json.dumps(run.incident_payload())))
            c.execute("insert into aiops.runs(run_id,incident_id,mode,scenario_id,status,version,idempotency_key) values(%s,%s,'DEMO','CI-INGEST','CREATED',1,%s)",
                      (run.run_id,run.incident_id,"test:"+run.run_id))
            for stage in ("VERIFY","RECONCILE","LEARN"):
                c.execute("insert into aiops.run_stage_state(run_id,stage,state) values(%s,%s,'PENDING')",(run.run_id,stage))
            for i in range(1,4):
                alias = "O00"+str(i)
                eid = "EVD-"+str(i)*16
                payload = dict(run_id=run.run_id,incident_id=run.incident_id,
                               resource="NODE-CI-ENT-CACHE-PAY",signal=alias)
                ph = digest(payload)
                refs[alias] = dict(evidence_id=eid,payload_hash=ph)
                c.execute("insert into aiops.evidence(evidence_id,source,claim,confidence,provenance,payload_hash,payload) values(%s,'v3-synthetic-ingestion','CI',1,%s,%s,%s)",
                          (eid,json.dumps(dict(synthetic=True,run_id=run.run_id)),ph,json.dumps(payload)))
        self.refs = refs

    def canonical(self, joined, path, source, env, *, expected_batch_sha256):
        self.assertEqual(expected_batch_sha256,self.run_context.batch_sha256)
        self.assertEqual(source,self.source)
        return {**{k:joined[k] for k in ("run_id","incident_id","source_sha","review_id",
            "target_id","action_sha256","verify_record_sha256","component_verdict","plan_sha256","resource")},
            "classification":"E32_CACHE_ORIGINAL_SIGNALS_READBACK_ONLY",
            "incident_type":"CACHE_CONNECTION_FAILURE","canonical_batch_sha256":expected_batch_sha256,
            "joined_receipt_sha256":digest(joined),"production_authorized":False,
            "learn_eligible":False,"signed_installation_qualified":False,
            "post_action_evidence_created":False,"operational_decision":"DENY",
            "original_signals":self.refs}

    def check_outcome(self, recovered, expected):
        self.prepare(recovered=recovered)
        self.seed()
        temporal = NativeTemporalReadback()
        temporal.setUp()
        temporal.history.workflow_id = self.run_context.run_id
        start = temporal.events[0].workflow_execution_started_event_attributes
        start.original_execution_run_id = start.first_execution_run_id = PIN
        action = CacheOwnerAttempts(self.path).read_completed(self.pair[1]["admission_id"])
        temporal.handle.result.return_value = action
        self.pair[1]["temporal_history"] = {**temporal_history_proof(self.run_context.run_id,
            action,temporal.history),"temporal_run_id":PIN}
        connect = AsyncMock(return_value=temporal.client)
        with patch("dependency_cache_native_snapshot.reread_private_snapshot",
                   side_effect=self.canonical) as read:
            result = reconcile_completed_cache(self.run_context.run_id,self.run_context.incident_id,
                owner_directory=self.path.parent,read_job_completion=self.live,env=self.env,
                connect_temporal=connect,**self.pins)
        connect.assert_awaited_once_with()
        temporal.client.get_workflow_handle.assert_called_once_with(self.run_context.run_id,run_id=PIN)
        temporal.handle.fetch_history.assert_awaited_once_with()
        temporal.handle.result.assert_awaited_once_with(follow_runs=False)
        self.assertEqual(result["status"],expected)
        self.assertEqual(result["temporal_run_id"],PIN)
        self.assertFalse(result["learn_eligible"])
        self.assertFalse(result["production_authorized"])
        self.assertEqual(self.calls,[(self.run_context.run_id,PIN)])
        read.assert_called_once()
        self.assertEqual(self.target.attempts,1)
        with db() as c:
            self.assertEqual(c.execute("select status,version from aiops.runs where run_id=%s",
                                      (self.run_context.run_id,)).fetchone(),(expected,4))
            event,=c.execute("select payload from aiops.run_events where event_type='E32_OUTCOME_RECONCILED'").fetchone()
            self.assertEqual(event,{k:v for k,v in result.items() if k!="idempotent"})
            self.assertEqual(c.execute("select count(*) from aiops.command_receipts").fetchone()[0],2)

    def test_native_recovered_closes_core(self):
        self.check_outcome(True,"RESOLVED")

    def test_native_nonrecovery_blocks_core(self):
        self.check_outcome(False,"BLOCKED")
