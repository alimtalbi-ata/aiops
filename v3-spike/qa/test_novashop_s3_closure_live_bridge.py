from contextlib import ExitStack
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import novashop_s3_closure_live_bridge as m
from novashop_s3_lab_db_peer import LabDatabasePeer
from test_novashop_s3_closure_plan import PIN


class BridgeContract(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.environment=stack.enter_context(patch.dict(m.os.environ, {
            "NOVASHOP_E34_CLOSURE_READBACK":"1","GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted",
        }))
        self.rid="RUN-AAAABBBBCCCCDDDD"
        self.iid="INC-CI-INGEST-"+"a"*32
        self.conn=Mock(autocommit=True)
        self.conn.execute.return_value.fetchone.return_value=("CREATED",1)
        self.peer=LabDatabasePeer("/tmp/isolated", "123", 123, "aiops", "aiops")
        self.install=SimpleNamespace(pin=PIN)
        self.report={"run_id":self.rid,"incident_id":self.iid,"runtime_sha256":"a"*64,"evidence_sha256":m.digest([])}
        self.owner=Mock(return_value=({"evidence":[]}, {"policy":1}, {"effect":2}, {"history":3}, {"verify":4}))
        self.acquire=stack.enter_context(patch.object(m,"_acquire_live",return_value=SimpleNamespace(
            report=self.report, read_owner=self.owner, confirm_runtime=lambda:"a"*64)))
        self.verify_peer=stack.enter_context(patch.object(m,"confirm_peer"))
        self.record=stack.enter_context(patch.object(m,"_record_closure", return_value={"terminal_status":"RESOLVED"}))
        self.source=Mock(return_value={"core":"c","evidence":"e","postgres":"p"})

    def call(self):
        return m._reconcile_original(self.conn,self.peer,self.source,installation=self.install)

    def test_exact_run_uses_guarded_connection_and_live_reader(self):
        self.assertEqual(self.call(),{"acquisition":self.report,"core":{"terminal_status":"RESOLVED"}})
        p,k=self.record.call_args
        self.assertEqual(p,(self.conn,self.rid,1))
        self.assertEqual(self.conn.execute.call_args.args[1],(self.rid,self.iid))
        self.assertEqual(k["read_owner"](),self.owner.return_value[1:])
        self.owner.return_value=({"evidence":["foreign"]}, {}, {}, {}, {})
        with self.assertRaises(ValueError):
            k["read_owner"]()
        self.assertEqual(k["installation_sha256"],k["confirm_runtime"]())
        self.assertTrue(k["admit_database"](self.conn))
        self.verify_peer.assert_called_with(self.conn,self.peer)
        with self.assertRaises(ValueError):
            k["admit_database"](Mock())
        self.source.return_value={"core":"replaced","evidence":"e","postgres":"p"}
        self.assertNotEqual(k["installation_sha256"],k["confirm_runtime"]())

    def test_no_write_when_peer_or_run_is_not_qualified(self):
        self.verify_peer.side_effect=ValueError("not peer")
        with self.assertRaises(ValueError):
            self.call()
        self.acquire.assert_not_called()
        self.verify_peer.side_effect=None
        self.conn.execute.return_value.fetchone.return_value=("RESOLVED",3)
        with self.assertRaises(ValueError):
            self.call()
        self.record.assert_not_called()

    def test_no_closure_when_source_identity_missing(self):
        for invalid in (None, {}, [], "untrusted"):
            with self.subTest(invalid=invalid):
                self.source.return_value=invalid
                with self.assertRaises(ValueError):
                    self.call()
                self.record.assert_not_called()

    def test_no_closure_when_evidence_readback_is_foreign(self):
        self.owner.return_value=({"evidence":["foreign"]}, {}, {}, {}, {})
        self.report["evidence_sha256"]=m.digest([])
        # The owner reader is called inside the transactional closure callback.
        self.record.side_effect=lambda *args, **kwargs: kwargs["read_owner"]()
        with self.assertRaises(ValueError):
            self.call()
        self.record.assert_called_once()

    def test_no_default_permission(self):
        self.environment.pop("NOVASHOP_E34_CLOSURE_READBACK")
        with self.assertRaises(ValueError):
            self.call()
        self.verify_peer.assert_not_called()
        self.record.assert_not_called()
