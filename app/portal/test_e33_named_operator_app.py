"""HTTP boundary only: no named approval, Worker or real OIDC session."""
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from fastapi import APIRouter
from fastapi.testclient import TestClient

class Gate:
    require_named = True

class ForbiddenApproval:
    def __init__(self, *_):
        raise AssertionError("an invalid HTTP request reached approval")

def module(name, **kwargs):
    out = ModuleType(name)
    out.__dict__.update(kwargs)
    return out

portal = module("portal", __path__=[])
session = module("portal.oidc_session", _config=lambda: SimpleNamespace(origin="https://e33.example.test"),
                 router=APIRouter())
reader = Mock(side_effect=ValueError("no named session"))
permission = module("portal.e33_decision_permission", PERMISSION="e33:decide", bind_actor_reader=reader,
                    digest=lambda _: "a"*64)
grant = module("portal.e33_core_permission_source", read_grant=lambda _: None, read_tenant=lambda *_: None)
stubs = {"portal":portal, session.__name__:session, permission.__name__:permission,
         grant.__name__:grant, "hitl_demo":module("hitl_demo",DurableApprovalGate=Gate),
         "n8n_hitl_authorization":module("n8n_hitl_authorization",N8nNamedApproval=ForbiddenApproval)}
path = Path(__file__).with_name("e33_named_operator_app.py")
spec = importlib.util.spec_from_file_location("e33_http_under_test", path)
m = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, stubs):
    spec.loader.exec_module(m)

class PrivateDecisionEndpoint(unittest.TestCase):
    def setUp(self):
        reader.reset_mock()
        with patch.dict(sys.modules, stubs):
            self.app = m.compose_private_e33_decision_app(Gate(), "N8N-"+"a"*32, lambda _: {}, enabled=True)
        self.client = TestClient(self.app, base_url="https://e33.example.test")

    def test_denies_unauthenticated_get_without_leaking_dossier(self):
        r = self.client.get(m.PATH)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json(), {"state":"DENY","production_authorized":False})
        self.assertEqual(r.headers["cache-control"], "no-store")
        self.assertIn("frame-ancestors 'none'", r.headers["content-security-policy"])

    def test_rejects_foreign_origin_and_forwarded_headers_before_approval(self):
        receipt = {"plan_sha256":"a"*64,"approved":"yes"}
        for headers in ({}, {"Origin":"https://other.example.test"},
                        {"Origin":"https://e33.example.test","Forwarded":"proto=https"}):
            with self.subTest(headers=headers):
                r=self.client.post(m.PATH,data=receipt,headers=headers)
                self.assertEqual(r.status_code,403)
        reader.assert_not_called()

    def test_parser_refuses_extra_or_duplicate_fields(self):
        for raw in (b"", b"approved=yes&approved=no", b"approved=maybe&plan_sha256="+b"a"*64,
                    b"approved=yes&plan_sha256="+b"a"*64+b"&run=other", b"x"*257):
            with self.subTest(raw=raw), self.assertRaises((ValueError, UnicodeError)):
                m.fields(raw)
        self.assertEqual(m.fields(b"approved=no&plan_sha256="+b"a"*64), ("a"*64,False))

    def test_factory_disabled_by_default(self):
        with self.assertRaises(ValueError):
            m.compose_private_e33_decision_app(Gate(), "N8N-"+"a"*32, lambda _: {})
