"""Composition guards only: no named user, Policy admission, Worker or effect."""
from pathlib import Path
import importlib.util
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock, patch


class Gate:
    require_named=True

class Owner:
    pass

class EvidenceConfig:
    evidence_port = 18112

def module(name, **kwargs):
    out = ModuleType(name)
    out.__dict__.update(kwargs)
    return out


screen = Mock(return_value=object())
worker = AsyncMock()
policy = Mock()
reader = Mock(side_effect=ValueError("no named grant"))
stubs = {
    "n8n_guarded_evidence":module("n8n_guarded_evidence",N8nEvidenceReadback=EvidenceConfig),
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
        with patch.dict(sys.modules, {"n8n_guarded_evidence":stubs["n8n_guarded_evidence"]}):
            return m.compose_episode(gate=Gate(),owner=Owner(),receipt={},ledger=object(),guard=EvidenceConfig(),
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


    async def test_configured_persistence_is_bound_to_completed_run(self):
        target = "d"*32
        proof = {"observation":{"target_id":target}}
        ledger = SimpleNamespace(clock=object())
        guard = EvidenceConfig()
        connection = MagicMock()
        connect = Mock(return_value=connection)
        journal_reader = MagicMock()
        issue = Mock()
        storage = {"journal":Path("/tmp/e33-private/action.db"),
                   "policy_journal":Path("/tmp/e33-private/policy.db"),
                   "connect_core":connect}
        plan = {"run_id":self.run_id,"review_record_sha256":"e"*64}
        admission = {"run_id":self.run_id}
        owner = Owner()
        owner._n8n_admission_sha256 = "c"*64
        grant = {"admission_id":"LAB-"+"f"*32,"admission_sha256":"a"*64}
        issue.return_value = grant
        executor = object()
        persist = AsyncMock(return_value={"receipt":{"receipt_sha256":"1"*64}})
        async def run(owner_arg,args,**kw):
            self.assertIs(owner_arg,executor)
            self.assertEqual(args,{**grant,"review_id":self.review_id,"plan_sha256":"c"*64})
            callback=kw["persist_outcome"]
            with self.assertRaises(ValueError):
                await callback(object(),run_id="RUN-"+"B"*16)
            persist.assert_not_awaited()
            return await callback("native-client",namespace="v3-e33-disposable-fixture",
                run_id=self.run_id,temporal_run_id="7b7e2dfc-8e6a-445e-bc84-44db52813a82",args=args)
        # Controlled composition only: no named actor, real target or DB.
        with patch.object(m,"digest",side_effect=lambda x: "b"*64 if isinstance(x,list) else "c"*64), \
             patch.object(m,"read_admission",return_value=admission), \
             patch.object(m,"prepare_n8n",return_value=plan), \
             patch.object(m,"bind_actor_reader",return_value=object()), \
             patch.object(m,"N8nNamedApproval",return_value=SimpleNamespace(
                 read_authorization=lambda _:{"run_id":self.run_id,"plan_sha256":"c"*64})), \
             patch.object(m,"N8nEnterpriseAdmissionJournal",return_value=SimpleNamespace(issue=issue)), \
             patch.object(m,"N8nExecutionOwner",return_value=executor), \
             patch.object(m,"run_private_fixture",side_effect=run), \
             patch.dict(sys.modules,{"n8n_guarded_evidence":stubs["n8n_guarded_evidence"],"e33_verify_journal_readback":module("e33_verify_journal_readback",open_private_journal=journal_reader),"e33_verify_core_evidence_readback":module(
                 "e33_verify_core_evidence_readback",persist_verified_context=persist)}):
            episode=m.compose_episode(gate=Gate(),owner=owner,receipt=proof,ledger=ledger,guard=guard,
                run_id=self.run_id,review_id=self.review_id,core_port=18110,token="fixture",
                evidence_port=18112,connect_policy=lambda:None,connect_attempts=lambda:None,
                enabled=lambda:True,verify_storage=storage)
            req=SimpleNamespace(method="POST",url=SimpleNamespace(scheme="https",path="/e33/submit",query=""),
                                headers=Headers(host="e33.example.test",origin="https://e33.example.test"))
            journal_reader.side_effect = OSError("storage unavailable")
            with self.assertRaisesRegex(OSError,"storage unavailable"):
                await episode.launch_after_separate_confirmation(req,"c"*64,temporal_port=7233,confirmed=True)
            issue.assert_not_called()
            persist.assert_not_awaited()
            journal_reader.side_effect = None
            journal_reader.reset_mock()
            result=await episode.launch_after_separate_confirmation(req,"c"*64,temporal_port=7233,confirmed=True)
            self.assertEqual([call.args[0] for call in journal_reader.call_args_list],
                             [storage["journal"],storage["policy_journal"]])
            connection.__enter__.return_value.execute.assert_any_call("SET TRANSACTION READ ONLY")
            issue.assert_called_once_with(self.review_id)
            self.assertEqual(result,persist.return_value)
            persist.assert_awaited_once_with("native-client",namespace="v3-e33-disposable-fixture",
                run_id=self.run_id,temporal_run_id="7b7e2dfc-8e6a-445e-bc84-44db52813a82",
                args={**grant,"review_id":self.review_id,"plan_sha256":"c"*64},target_id=target,
                clock=ledger.clock,guard=guard,core_port=18110,token="fixture",evidence_port=18112,**storage)
