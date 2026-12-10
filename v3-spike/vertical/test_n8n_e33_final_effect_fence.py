"""Run the actual owner fence with a durable SQLite attempt and inert dependencies."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from threading import RLock
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


def module(name, **kwargs):
    out = ModuleType(name)
    out.__dict__.update(kwargs)
    return out


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


policy = module("policy", __path__=[])
worker = module("worker", __path__=[])
deps = {
    "policy":policy, "worker":worker,
    "policy.lab_admission_journal":module("policy.lab_admission_journal",N8nEnterpriseAdmissionJournal=object),
    "n8n_hitl_authorization":module("n8n_hitl_authorization",N8nNamedApproval=object),
    "enterprise_proxy_preaction":module("enterprise_proxy_preaction",EnterprisePreactionOwner=object),
    "n8n_measured_handoff":module("n8n_measured_handoff",read_admission=None),
    "enterprise_proxy_policy_preflight":module("enterprise_proxy_policy_preflight",prepare_n8n=None),
    "worker.v3_autonomous_contract":module("worker.v3_autonomous_contract",validate_n8n_enterprise_consumption=Mock()),
    "lab_enterprise_component_proxies":module("lab_enterprise_component_proxies",digest=digest,require=require,count=Mock(),N=5),
}
path = Path(__file__).with_name("n8n_enterprise_execution_owner.py")
spec = importlib.util.spec_from_file_location("e33_effect_boundary_under_test", path)
m = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, deps):
    spec.loader.exec_module(m)


class FinalFence(unittest.TestCase):
    def episode(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db_path = Path(tmp.name) / "attempts.db"
        def connect():
            return sqlite3.connect(db_path)
        with connect() as db:
            db.execute("CREATE TABLE n8n_e33_action_attempts(admission_id TEXT PRIMARY KEY, run_id TEXT UNIQUE, "
                       "target_id TEXT UNIQUE, state TEXT NOT NULL, payload TEXT NOT NULL, payload_hash TEXT NOT NULL)")
        owner = object.__new__(m.N8nExecutionOwner)
        owner.connect = connect
        owner.run_id = "RUN-" + "A"*16
        owner.enabled = lambda: True
        owner._run = Mock(return_value={"run_id":owner.run_id})
        p = {"run_id":owner.run_id,"target_id":"a"*32,"owner_id":"b"*32,
             "observation_sha256":"c"*64,"deadline_monotonic_ns":100}
        owner.preflight = Mock(return_value=p)
        args = {"review_id":"N8N-"+"d"*32, "plan_sha256":digest(p),
                "admission_id":"LAB-"+"e"*32, "admission_sha256":"f"*64}
        auth = {"decision":"fixture-approval-shape"}
        owner.approval = SimpleNamespace(read_authorization=Mock(return_value=auth))
        binding = {"run_id":owner.run_id,"plan_sha256":args["plan_sha256"]}
        base = {"admission_sha256":args["admission_sha256"],"record":{"binding":binding}}
        owner.policy = SimpleNamespace(read=Mock(side_effect=[{**base,"consumed_at":None},
                                       {**base,"consumed_at":"once"}]),
                                       consume=Mock(return_value={"binding":binding,"consumed_at":"once"}))
        target = SimpleNamespace(restore=Mock())
        owner.owner = SimpleNamespace(_lock=RLock(), _target=target,
                                      read_for_review=Mock(return_value={**p,"fresh_probe":{}}),
                                      admission_deadline=lambda _:100)
        owner.receipt = {}
        return owner, args, auth, target

    def assert_blocked(self, owner, args, target, reason):
        with self.assertRaisesRegex(ValueError, reason):
            owner.execute(args, workflow_id=owner.run_id)
        target.restore.assert_not_called()
        self.assertEqual(owner.policy.consume.call_count, 1)
        with owner.connect() as db:
            self.assertEqual(db.execute("SELECT state FROM n8n_e33_action_attempts").fetchone(),("RESERVED",))

    def test_deadline_crossed_after_the_final_probe_never_restores(self):
        owner, args, _, target = self.episode()
        with patch.object(m.time, "monotonic_ns", side_effect=[99,100]):
            self.assert_blocked(owner,args,target,"deadline expired before physical effect")

    def test_revocation_after_consumption_never_restores(self):
        owner, args, auth, target = self.episode()
        owner.approval.read_authorization.side_effect = [auth, auth, {"decision":"revoked-fixture"}]
        with patch.object(m.time, "monotonic_ns", return_value=99):
            self.assert_blocked(owner,args,target,"approval changed before physical effect")


    def test_reserved_effect_cannot_be_retried_on_a_reopened_owner(self):
        for stop in ("revocation", "expiry"):
            with self.subTest(stop=stop):
                owner, args, auth, target = self.episode()
                if stop == "revocation":
                    owner.approval.read_authorization.side_effect = [
                        auth, auth, {"decision": "revoked-fixture"}]
                    with patch.object(m.time, "monotonic_ns", return_value=99):
                        self.assert_blocked(owner, args, target, "approval changed before physical effect")
                else:
                    with patch.object(m.time, "monotonic_ns", side_effect=[99, 100]):
                        self.assert_blocked(owner, args, target, "deadline expired before physical effect")

                # Rebuild the caller and reconnect to the same persisted SQLite journal.
                # Make the other fixture dependencies permissive; the point is to
                # isolate the consumed Policy receipt and the durable reservation.
                reopened = object.__new__(m.N8nExecutionOwner)
                reopened.__dict__.update(owner.__dict__)
                reopened._completion = None
                reopened.approval = SimpleNamespace(read_authorization=Mock(return_value=auth))
                binding = {"run_id": owner.run_id, "plan_sha256": args["plan_sha256"]}
                record = {"record": {"binding": binding}}
                reopened.policy = SimpleNamespace(read=Mock(return_value={
                    **record, "admission_sha256": args["admission_sha256"], "consumed_at": "once"
                }), consume=Mock())
                with reopened.connect() as db:
                    before = db.execute("SELECT * FROM n8n_e33_action_attempts").fetchall()

                with self.assertRaisesRegex(ValueError, "unavailable Policy admission"):
                    reopened.execute(args, workflow_id=owner.run_id)
                replacement = {**args, "admission_id": "LAB-" + "0"*32, "admission_sha256": "1"*64}
                reopened.policy.read.return_value = {
                    **record, "admission_sha256": replacement["admission_sha256"], "consumed_at": None
                }
                with self.assertRaisesRegex(sqlite3.IntegrityError, "UNIQUE constraint failed"):
                    reopened.execute(replacement, workflow_id=owner.run_id)
                with reopened.connect() as db:
                    self.assertEqual(db.execute("SELECT * FROM n8n_e33_action_attempts").fetchall(), before)
                self.assertEqual(len(before), 1)
                reopened.policy.consume.assert_not_called()
                target.restore.assert_not_called()

    def prepare_consume_time(self, owner, args, stamp):
        used = owner.policy.consume.return_value
        used["consumed_at"] = stamp
        record = {"admission_sha256":args["admission_sha256"],"record":{"binding":used["binding"]}}
        owner.policy.read.side_effect = [{**record,"consumed_at":None},{**record,"consumed_at":stamp}]

    def test_future_consumption_never_invokes_restore(self):
        owner, args, _, target = self.episode()
        self.prepare_consume_time(owner, args, "2099-01-01T00:00:00Z")
        with patch.object(m.time, "monotonic_ns", return_value=99):
            self.assert_blocked(owner, args, target, "consumption must precede")

    def test_boundary_timestamp_is_in_persisted_receipt(self):
        owner, args, _, target = self.episode()
        stamp = "2020-01-01T00:00:00+00:00"
        self.prepare_consume_time(owner, args, stamp)
        target.state = "RESTORED"
        with patch.object(m.time, "monotonic_ns", return_value=99):
            result = owner.execute(args, workflow_id=owner.run_id)
        target.restore.assert_called_once_with(target_id="a"*32)
        self.assertLess(m.datetime.fromisoformat(stamp), m.datetime.fromisoformat(result["effect_invoked_at"]))
        self.assertLessEqual(m.datetime.fromisoformat(result["effect_invoked_at"]),
                             m.datetime.fromisoformat(result["completed_at"]))
        with owner.connect() as db:
            state, raw, sha = db.execute("SELECT state,payload,payload_hash FROM n8n_e33_action_attempts").fetchone()
        self.assertEqual((state, json.loads(raw), sha), ("COMPLETED", result, digest(result)))
