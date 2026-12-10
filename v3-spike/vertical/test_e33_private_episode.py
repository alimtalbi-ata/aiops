"""Composition guards only: no named user, Policy admission, Worker or effect."""
from pathlib import Path
import importlib.util
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch


class Gate:
    require_named=True

class Owner:
    pass

def module(name, **kwargs):
    out = ModuleType(name)
    out.__dict__.update(kwargs)
    return out


screen = Mock(return_value=object())
worker = AsyncMock()
policy = Mock()
reader = Mock(side_effect=ValueError("no named grant"))
stubs = {
    "hitl_demo":module("hitl_demo",DurableApprovalGate=Gate),
    "n8n_enterprise_execution_owner":module("n8n_enterprise_execution_owner",N8nExecutionOwner=object),
    "n8n_e33_private_worker":module("n8n_e33_private_worker",run_private_fixture=worker),
    "n8n_hitl_authorization":module("n8n_hitl_authorization",N8nNamedApproval=Mock()),
    "enterprise_proxy_preaction":module("enterprise_proxy_preaction",EnterprisePreactionOwner=Owner),
    "enterprise_proxy_policy_preflight":module("enterprise_proxy_policy_preflight",prepare_n8n=Mock()),
    "n8n_measured_handoff":module("n8n_measured_handoff",read_admission=Mock()),
    "policy":module("policy",__path__=[]),
    "policy.lab_admission_journal":module("policy.lab_admission_journal",N8nEnterpriseAdmissionJournal=policy),
    "portal":module("portal",__path__=[]),
    "portal.e33_core_permission_source":module("portal.e33_core_permission_source",read_grant=Mock(),read_tenant=Mock()),
    "portal.e33_decision_permission":module("portal.e33_decision_permission",bind_actor_reader=reader,digest=Mock()),
    "portal.e33_named_operator_app":module("portal.e33_named_operator_app",compose_private_e33_decision_app=screen),
    "portal.oidc_session":module("portal.oidc_session",_config=lambda:SimpleNamespace(origin="https://e33.example.test")),
}
path=Path(__file__).with_name("e33_private_episode.py")
spec=importlib.util.spec_from_file_location("e33_episode_under_test",path)
m=importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {**stubs,spec.name:m}):
    spec.loader.exec_module(m)


class Headers(dict):
    def getlist(self,k):
        return [self[k]] if k in self else []


class Composition(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for stub in (screen,worker,policy,reader):
            stub.reset_mock()
        self.run_id = "RUN-"+"A"*16
        self.review_id = "N8N-"+"b"*32

    def compose(self, enabled=True):
        return m.compose_episode(gate=Gate(),owner=Owner(),receipt={},ledger=object(),guard=object(),
                                 run_id=self.run_id,review_id=self.review_id,core_port=18110,token="fixture",
                                 evidence_port=18112,connect_policy=lambda:None,connect_attempts=lambda:None,
                                 enabled=lambda:enabled)

    def test_composition_is_disabled_by_default_and_never_issues(self):
        with self.assertRaises(ValueError):
            self.compose(False)
        episode=self.compose()
        self.assertEqual(episode.run_id,self.run_id)
        screen.assert_called_once()
        policy.assert_not_called()
        worker.assert_not_awaited()

    async def test_decision_page_request_is_not_a_submission(self):
        episode=self.compose()
        req=SimpleNamespace(method="POST",url=SimpleNamespace(scheme="https",path="/e33/decision",query=""),
                            headers=Headers(host="e33.example.test",origin="https://e33.example.test"))
        with self.assertRaises(ValueError):
            await episode.launch_after_separate_confirmation(req,"c"*64,temporal_port=7233,confirmed=True)
        reader.assert_not_called()
        policy.assert_not_called()

    async def test_missing_confirmation_or_grant_never_issues(self):
        episode=self.compose()
        req=SimpleNamespace(method="POST",url=SimpleNamespace(scheme="https",path="/e33/submit",query=""),
                            headers=Headers(host="e33.example.test",origin="https://e33.example.test"))
        with self.assertRaises(ValueError):
            await episode.launch_after_separate_confirmation(req,"c"*64,temporal_port=7233)
        reader.assert_not_called()
        with self.assertRaisesRegex(ValueError,"no named grant"):
            await episode.launch_after_separate_confirmation(req,"c"*64,temporal_port=7233,confirmed=True)
        reader.assert_called_once()
        policy.assert_not_called()
        worker.assert_not_awaited()
