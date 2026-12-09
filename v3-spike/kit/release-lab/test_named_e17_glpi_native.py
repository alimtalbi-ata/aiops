"""Only the new GLPI submission boundary; no Docker, network or old retests."""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
from named_e17_glpi_native import submit_verified, digest

SOURCE="a"*40
RID="RUN-"+"B"*16

class SubmitVerified(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.journal=self.root/"attempt.json"
        self.result=self.root/"ticket.json"
        fields={"name":"[SYNTHETIC] HTTP latency regression - "+RID,"content":"Run: "+RID+"\nOperational decision: DENY"}
        self.draft={"classification":"V3_E17_GLPI_DRAFT_ONLY","source_sha":SOURCE,"run_id":RID,
                    "incident_id":"INC-CI-INGEST-"+"c"*32,"draft":fields,"draft_sha256":digest(fields),
                    "core_readback_sha256":"d"*64,"ticket_id":None,"native_rest_created":False,
                    "production_authorized":False,"action_authorized":False}
        self.client=Mock()
        self.ticket={**fields,"id":1,"status":1,"entities_id":0}
        self.client.read_ticket.return_value=(self.ticket,[])
        self.live=Mock()
        self.identity=Mock()
        self.images={"glpi":{"reference":"glpi/glpi@sha256:"+"e"*64},
                     "glpi-db":{"reference":"mariadb@sha256:"+"f"*64}}
        def create(client,fields):
            self.assertEqual(json.loads(self.journal.read_text())["state"],"UNKNOWN")
            self.assertEqual(fields,{**self.draft["draft"],"entities_id":0,"status":1})
            self.assertIs(client,self.client)
            return 1
        self.post=Mock(side_effect=create)

    def call(self):
        return submit_verified(self.draft,SOURCE,self.journal,self.result,self.client,
                               self.post,self.live,self.identity,self.images)

    def test_exact_success_and_no_replay(self):
        receipt=self.call()
        self.assertEqual(receipt["native_ticket_sha256"],digest([self.ticket,[]]))
        self.assertEqual(json.loads(self.result.read_text()),receipt)
        self.assertEqual(self.live.call_count,2)
        self.assertEqual(self.identity.call_count,2)
        with self.assertRaises(ValueError): self.call()
        self.post.assert_called_once()

    def test_ambiguous_post_never_retried(self):
        self.post.side_effect=TimeoutError("fixture")
        with self.assertRaises(TimeoutError): self.call()
        self.assertEqual(json.loads(self.journal.read_text())["state"],"UNKNOWN")
        self.assertFalse(self.result.exists())
        with self.assertRaises(ValueError): self.call()
        self.post.assert_called_once()

    def test_foreign_readback_retains_unknown(self):
        self.client.read_ticket.return_value=({**self.ticket,"id":2},[])
        with self.assertRaises(ValueError): self.call()
        self.assertTrue(self.journal.exists())
        self.assertFalse(self.result.exists())
        with self.assertRaises(ValueError): self.call()
        self.post.assert_called_once()

    def test_changed_live_core_before_or_after(self):
        self.live.side_effect=ValueError("changed")
        with self.assertRaises(ValueError): self.call()
        self.post.assert_not_called()
        self.assertFalse(self.journal.exists())
        self.live.side_effect=[None,ValueError("changed")]
        with self.assertRaises(ValueError): self.call()
        self.assertTrue(self.journal.exists())
        self.assertFalse(self.result.exists())
        with self.assertRaises(ValueError): self.call()
        self.post.assert_called_once()

    def test_foreign_draft_denied_before_post(self):
        original=copy.deepcopy(self.draft)
        for key,value in (("source_sha","0"*40),("draft_sha256","0"*64),
                          ("production_authorized",True),("ticket_id",7)):
            self.draft={**original,key:value}
            with self.subTest(key=key),self.assertRaises(ValueError): self.call()
        self.post.assert_not_called()
        self.assertFalse(self.journal.exists())

if __name__=="__main__":
    unittest.main()
