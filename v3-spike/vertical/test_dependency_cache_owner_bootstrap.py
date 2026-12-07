"""Isolated configuration and launch checks; no Compose or service activation."""
from contextlib import contextmanager
import os
import unittest
from unittest.mock import patch

import dependency_cache_owner_bootstrap as boot
import test_dependency_cache_policy_owner as fixture

CONFIG = {"AIOPS_V3_E32_CACHE_POLICY_OWNER":"1", "AIOPS_V3_E32_POLICY_READBACK":"1",
          "E32_OWNER_INTERNAL_LAB":"1", boot.ACTION:"a"*64, boot.READ:"b"*64,
          boot.PREFLIGHT:"c"*64, boot.READER:"d"*64, "V3_LAB_TOKEN":"e"*64}


class CacheOwnerBootstrapTest(unittest.TestCase):
    setUp = fixture.CachePolicyOwnerTest.setUp

    def test_bad_mode_or_conflicting_roles_fail_closed(self):
        for key, value in (("AIOPS_V3_E32_CACHE_POLICY_OWNER","0"), (boot.PREFLIGHT,"a"*64),
                           (boot.READER,"bad"), ("AIOPS_INTERNAL_TOKEN","d"*64)):
            with self.subTest(key=key), patch.dict(os.environ, CONFIG | {key:value}, clear=True):
                with self.assertRaises(ValueError):
                    boot.role_config()

    def test_ready_only_binds_exact_owner_no_action_or_state_write(self):
        started=[]
        @contextmanager
        def private_server(journal, **opts):
            self.assertIsNone(journal)
            self.assertTrue(opts["internal_lab"])
            self.assertTrue(opts["enabled"]())
            self.assertEqual(opts["review_id"],self.request["review_id"])
            self.assertEqual((opts["action_token"],opts["read_token"],opts["policy_preflight_token"]),
                             (CONFIG[boot.ACTION],CONFIG[boot.READ],CONFIG[boot.PREFLIGHT]))
            started.append(True)
            yield
        with patch.dict(os.environ,CONFIG,clear=True), patch.object(boot,"dependency_owner_server",private_server):
            with boot.cache_policy_owner_window(owner=self.owner,ledger=None,receipt=self.owner._receipt,
                    review_id=self.request["review_id"],run_id=self.run["run_id"],
                    read_context=self.adapter._context,publication_guard=None,db_path=self.db,
                    source_sha="a"*40) as handoff:
                self.assertEqual(handoff["classification"],"E32_CACHE_POLICY_OWNER_READY_ONLY")
                self.assertEqual(handoff["plan_sha256"],self.request["plan_sha256"])
                self.assertEqual(handoff["target_id"],self.target.target_id)
                self.assertFalse(handoff["action_authorized"])
                self.assertFalse(handoff["production_authorized"])
                self.assertTrue(1 <= handoff["window_seconds"] <= 45)
                self.assertFalse(any(v in repr(handoff) for k,v in CONFIG.items() if len(v)==64))
        self.assertEqual(started,[True])
        self.assertEqual(self.target.attempts,0)
        self.assertFalse(self.db.exists())

    def test_verify_callback_runs_after_network_closes_not_during_live_owner(self):
        phases = []
        @contextmanager
        def private_server(*args, **opts):
            phases.append("open")
            try:
                yield
            finally:
                phases.append("closed")
        def verify(adapter):
            self.assertEqual(phases,["open","handoff","closed"])
            self.assertEqual(adapter._run_id,self.run["run_id"])
            phases.append("measured")
            return {"status":"NO_COMPLETION_WITNESS","verification":None}
        with patch.dict(os.environ,CONFIG,clear=True), patch.object(boot,"dependency_owner_server",private_server), \
                patch.object(boot,"record_cache_owner_verify",verify):
            with boot.cache_policy_owner_window(owner=self.owner,ledger=None,receipt=self.owner._receipt,
                    review_id=self.request["review_id"],run_id=self.run["run_id"],
                    read_context=self.adapter._context,publication_guard=None,db_path=self.db,
                    source_sha="a"*40,on_verify=lambda status:phases.append(status["status"])):
                phases.append("handoff")
        self.assertEqual(phases,["open","handoff","closed","measured","NO_COMPLETION_WITNESS"])
