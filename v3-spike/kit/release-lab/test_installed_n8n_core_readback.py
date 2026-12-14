import json
import unittest

from installed_n8n_core_readback import CORE_GET, check_on_receiver
from test_installed_n8n_evidence_admission import InstalledReceiptTests as Fixture


class ReadbackTests(unittest.TestCase):
    def setUp(self):
        f = Fixture()
        f.setUp()
        self.intake, self.pins = f.receipt, f.live
        self.core = dict(f.core, classification="V3_N8N_CANONICAL_MEASURED_HANDOFF_ONLY",
                         source="n8n-lab", admission="WAITING_FOR_MEASURED_ADAPTER",
                         target_node_id=None)
        self.cid = "d" * 64
        self.env = {}
        self.calls = []

    def execute(self, *args, **kw):
        self.calls.append((args, kw))
        return json.dumps(self.core).encode()

    def check(self, identity=None, execute=None):
        return check_on_receiver(self.intake, self.pins, self.cid,
                                 identity or (lambda: self.cid), execute or self.execute, self.env)

    def test_exact_receiver_one_authenticated_read(self):
        self.assertEqual(self.check()["operational_decision"], "DENY")
        self.assertEqual(self.calls, [(("exec", self.cid, "python", "-c", CORE_GET, self.core["run_id"]),
                                       {"env": self.env, "timeout": 12})])
        compile(CORE_GET, "<core-get>", "exec")

    def test_foreign_intake_does_not_exec(self):
        self.intake["receiver_daemon"] = "0" * 36
        with self.assertRaises(ValueError):
            self.check()
        self.assertEqual(self.calls, [])

    def test_core_denial_is_not_retried(self):
        def denied(*args, **kw):
            self.calls.append(args)
            raise RuntimeError("LAB Docker operation failed: exec")
        with self.assertRaises(RuntimeError):
            self.check(execute=denied)
        self.assertEqual(len(self.calls), 1)

    def test_restart_after_read_is_rejected(self):
        states = iter([self.cid, "e" * 64])
        with self.assertRaisesRegex(ValueError, "live Core changed"):
            self.check(identity=lambda: next(states))
        self.assertEqual(len(self.calls), 1)

    def test_foreign_target_contract_is_rejected(self):
        self.core["target_node_id"] = "NODE-CI-FOREIGN"
        with self.assertRaisesRegex(ValueError, "Core admission contract changed"):
            self.check()
