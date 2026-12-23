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
