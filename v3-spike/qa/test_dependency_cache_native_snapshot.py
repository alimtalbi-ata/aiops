"""Composition test: real owner SQLite and loopback fixture, simulated live inputs."""
import unittest
from unittest.mock import patch

from core.v3_e32_run_source import CanonicalRun
from core.v3_e32_select import select_reconciliation
from dependency_cache_durable_readback import DB
from dependency_cache_native_snapshot import native_cache_provider
from dependency_component_archive import digest
import test_dependency_cache_receipt_join as fixture

INSTALL = "12345678-2222-3333-4444-123456789abc"
PIN = "f1f741a1-7683-4f30-9e23-455d858f691e"
OTHER = "182741a1-7683-4f30-9e23-455d858f691e"


class NativeSnapshotTest(unittest.TestCase):
    setUp = fixture.CacheRecipeJoinTest.setUp
    complete = fixture.CacheRecipeJoinTest.complete
    receipts = fixture.CacheRecipeJoinTest.receipts

    def prepare(self, recovered=False):
        complete = self.complete
        self.complete = lambda: complete(temporal_run_id=PIN)
        owner, driver, source = self.receipts(recovered=recovered)
        driver["temporal_history"]["temporal_run_id"] = PIN
        self.pair = (owner, driver)
        self.source = source
        self.path = self.db.rename(self.db.with_name(DB))
        self.target.probe = lambda: self.fail("reader must not probe")
        self.adapter._completed_action_witness = None
        self.run_context = CanonicalRun(self.run["run_id"], self.run["incident_id"],
                                       1, self.run["incident_id"][-32:]+"a"*32)
        self.calls = []
        self.pins = dict(installation_id=INSTALL, source_sha=source, temporal_run_id=PIN)
        self.env = {"AIOPS_V3_E32_CANONICAL_RECEIPT_READER":"1","V3_LAB_TOKEN":"b"*64}

    def live(self, rid, pin):
        self.calls.append((rid,pin))
        return self.pair

    def provider(self):
        return native_cache_provider(**self.pins, owner_directory=self.path.parent,
                                     read_live_completion=self.live, env=self.env)

    def test_native_snapshot_from_existing_readers(self):
        self.prepare()
        def canonical(joined, path, source, env, *, expected_batch_sha256):
            self.assertEqual(source,self.source)
            self.assertEqual(expected_batch_sha256,self.run_context.batch_sha256)
            self.assertEqual(path.parent,self.path.parent)
            self.assertEqual(env,self.env)
            return {**{k:joined[k] for k in ("run_id","incident_id","source_sha","review_id",
                "target_id","action_sha256","verify_record_sha256","component_verdict","plan_sha256","resource")},
                "classification":"E32_CACHE_ORIGINAL_SIGNALS_READBACK_ONLY",
                "incident_type":"CACHE_CONNECTION_FAILURE","canonical_batch_sha256":expected_batch_sha256,
                "joined_receipt_sha256":digest(joined),"production_authorized":False,
                "learn_eligible":False,"signed_installation_qualified":False,
                "post_action_evidence_created":False,"operational_decision":"DENY",
                "original_signals":{"O00"+str(i):{"evidence_id":"EVD-"+str(i)*16,
                    "payload_hash":str(i)*64} for i in range(1,4)}}
        with patch("dependency_cache_native_snapshot.reread_private_snapshot",
                   side_effect=canonical) as read:
            provider=self.provider()
            result, receipts=select_reconciliation(self.run_context.run_id,
                installation_id=INSTALL,source_sha=self.source,
                read_snapshot=lambda rid: provider(self.run_context,**self.pins))
            self.assertEqual(result["transitions"],["RUNNING","BLOCKED"])
            self.assertEqual(receipts.owner["temporal_run_id"],PIN)
            self.assertEqual(self.calls,[(self.run_context.run_id,PIN)])
            read.assert_called_once()
            self.assertEqual(self.target.attempts,1)

    def test_foreign_pins_and_history_fail_before_canonical_reader(self):
        self.prepare()
        with patch("dependency_cache_native_snapshot.reread_private_snapshot") as read:
            provider=self.provider()
            with self.assertRaisesRegex(ValueError,"foreign native job"):
                provider(self.run_context,**(self.pins|{"temporal_run_id":OTHER}))
            self.assertEqual(self.calls,[])
            self.pair[1]["temporal_history"]["temporal_run_id"]=OTHER
            with self.assertRaisesRegex(ValueError,"foreign native Temporal"):
                provider(self.run_context,**self.pins)
            read.assert_not_called()
            self.assertEqual(self.target.attempts,1)
