import sys
import types
import unittest
from unittest.mock import patch, Mock
from test_keep_demo_bridge import delivery
from keep_owned_publication import publish_keep_lab

class PublicationTests(unittest.TestCase):
    def test_delegation(self):
        publisher = Mock(return_value={"production_authorized":False})
        module = types.SimpleNamespace(publish_owned=publisher)
        with patch.dict(sys.modules, {"portal.e17_owned_ingestion":module}):
            result = publish_keep_lab([delivery(),delivery()], tenant="lab", core_port=18001, token="x"*32, evidence_port=18002)
        self.assertEqual(result, {"production_authorized":False})
        args, kwargs = publisher.call_args
        self.assertEqual(len(args[0]),1)
        self.assertEqual(kwargs,dict(tenant="lab",core_port=18001,token="x"*32,evidence_port=18002))
    def test_invalid_never_publishes(self):
        publisher = Mock()
        with patch.dict(sys.modules, {"portal.e17_owned_ingestion":types.SimpleNamespace(publish_owned=publisher)}):
            with self.assertRaises(PermissionError):
                publish_keep_lab([delivery(tenant="other")],tenant="lab",core_port=18001,token="x"*32,evidence_port=18002)
        publisher.assert_not_called()

    def test_durable_cross_batch_conflict(self):
        import datetime as dt
        import tempfile
        from pathlib import Path
        from event_store import initialize, read
        from keep_owned_publication import publish_admitted_keep_lab
        publisher=Mock(return_value={"production_authorized":False})
        first=delivery()
        changed=delivery(severity="critical" if __import__("json").loads(first[1])["severity"]!="critical" else "warning")
        with tempfile.TemporaryDirectory() as tmp:
            store=Path(tmp)/"events.sqlite"
            initialize(store)
            now=dt.datetime.fromisoformat(first[0]["at"].replace("Z","+00:00"))
            kwargs=dict(store=store,now=now,tenant="lab",core_port=18001,token="x"*32,evidence_port=18002)
            with patch.dict(sys.modules,{"portal.e17_owned_ingestion":types.SimpleNamespace(publish_owned=publisher)}):
                publish_admitted_keep_lab([first],**kwargs)
                publish_admitted_keep_lab([first],**kwargs)
                with self.assertRaisesRegex(ValueError,"identity conflict"):
                    publish_admitted_keep_lab([changed],**kwargs)
            self.assertEqual(publisher.call_count,2)
            self.assertEqual(read(store,tenant="lab",instance=first[2],event=first[0]["event"]),first[0])
