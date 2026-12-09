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


class CaptureEnvelope(unittest.TestCase):
    """Reuse the submission fixture; this is not browser qualification."""
    def setUp(self):
        SubmitVerified.setUp(self)
        import base64
        import struct
        import zlib
        from named_e17_glpi_capture import capture
        self.capture=capture
        self.browser="sha256:"+"1"*64
        self.cid="2"*64
        self.images["glpi"]["engine_image_id"]="sha256:"+"3"*64
        (self.root/"named-demo-images.json").write_text(json.dumps({
            "browser_id":self.browser,"source_sha":SOURCE,"production_authorized":False}))
        self.receipt=SubmitVerified.call(self)
        self.live.reset_mock()
        self.identity.reset_mock()
        self.client.read_ticket.reset_mock()
        def chunk(tag, data):
            return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data)&0xffffffff)
        # Actual structurally valid synthetic PNG, never exported as evidence.
        self.png=b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",1920,1080,8,2,0,0,0))+chunk(
            b"IDAT",zlib.compress((b"\0"+b"\0"*(1920*3))*1080))+chunk(b"IEND",b"")
        self.envelope={"ticket_id":1,"run_id":RID,"blocked_requests":0,
                       "png":base64.b64encode(self.png).decode()}
        def execute(*args,**kwargs):
            if args[:2]==("image","inspect"):
                return json.dumps([{"Id":self.browser,"Config":{"Labels":{"org.opencontainers.image.revision":SOURCE}}}]).encode()
            if args[0]=="ps":
                return b""
            if args[:2]==("inspect","--type"):
                return json.dumps([{"Image":self.browser,"HostConfig":{
                    "NetworkMode":"container:"+self.cid,"ReadonlyRootfs":True,
                    "Privileged":False,"PortBindings":None},"Mounts":[]}]).encode()
            if args[:2]==("start","-a"):
                return json.dumps(self.envelope).encode()
            return b""
        self.execute=Mock(side_effect=execute)

    def capture_once(self):
        return self.capture(self.execute,self.root,SOURCE,self.draft,self.receipt,
                            self.cid,self.images,self.client,self.live,self.identity)

    def test_capture_png_signature_and_exact_receipt(self):
        import hashlib
        proof=self.capture_once()
        self.assertEqual(proof["sha256"],hashlib.sha256(self.png).hexdigest())
        self.assertEqual((self.root/proof["capture"]).read_bytes(),self.png)
        self.assertTrue(proof["ticket_readback_unchanged"])
        self.assertEqual(self.client.read_ticket.call_count,2)
        self.assertEqual(self.live.call_count,2)
        self.assertEqual(self.identity.call_count,2)
        self.post.assert_called_once()

    def test_capture_rejects_bad_png_and_changed_ticket(self):
        import base64
        self.envelope["png"]=base64.b64encode(b"\\x89PNG"+self.png[5:]).decode()
        with self.assertRaises(ValueError): self.capture_once()
        self.assertFalse((self.root/"glpi-e17-ticket-1920x1080.png").exists())
        self.envelope["png"]=base64.b64encode(self.png).decode()
        self.client.read_ticket.side_effect=[(self.ticket,[]),({**self.ticket,"status":2},[])]
        with self.assertRaises(ValueError): self.capture_once()
        self.assertFalse((self.root/"glpi-e17-ticket-1920x1080.png").exists())
        self.post.assert_called_once()

if __name__=="__main__":
    unittest.main()
