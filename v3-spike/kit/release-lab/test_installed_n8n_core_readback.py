import json
import unittest

from installed_n8n_core_readback import CORE_GET, canonical_sha, check_measurement_on_receiver, check_on_receiver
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

    def measurement(self):
        return {
            "classification": "V3_N8N_LOCAL_PROXY_MEASURED_HANDOFF_ONLY",
            "run_id": self.core["run_id"], "incident_id": self.core["incident_id"],
            "core_admission_sha256": canonical_sha(self.core),
            "family": "VCENTER_API_DOWN",
            "measurement_classification": "LOOPBACK_HTTP_MANAGEMENT_PROXY",
            "operational_decision": "DENY", "target_id": "a" * 32,
            "observation_sha256": "b" * 64, "live_freshness_attested": False,
            "vendor_connection": False, "ai_inference": False,
            "persisted_evidence": False, "action_authorized": False,
            "execution_submitted": False, "production_authorized": False,
            "worker_executions": 0,
        }

    def combined(self, measure, identity=None):
        return check_measurement_on_receiver(
            self.intake, self.pins, self.cid, identity or (lambda: self.cid),
            self.execute, self.env, measure)

    def test_measurement_historical_only_and_single_callback(self):
        data = self.measurement()
        digest = canonical_sha(data)
        seen = []
        def measure(run):
            seen.append(run)
            return dict(data, binding_sha256=digest)
        result = self.combined(measure)
        self.assertEqual(seen, [self.core["run_id"]])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(result["measurement_binding_sha256"], digest)
        self.assertTrue(result["historical_only"])
        self.assertFalse(result["action_authorized"])

    def test_foreign_admission_is_rejected_even_with_valid_checksum(self):
        for key, value in (("run_id", "RUN-" + "0" * 16),
                           ("incident_id", "foreign"),
                           ("core_admission_sha256", "0" * 64)):
            with self.subTest(key=key):
                data = self.measurement() | {key: value}
                with self.assertRaisesRegex(ValueError, "foreign measured admission"):
                    self.combined(lambda _: dict(data, binding_sha256=canonical_sha(data)))

    def test_tampered_measurement_is_rejected(self):
        data = self.measurement()
        checksum = canonical_sha(data)
        data["target_id"] = "0" * 32
        with self.assertRaisesRegex(ValueError, "changed measurement receipt"):
            self.combined(lambda _: dict(data, binding_sha256=checksum))

    def test_measurement_cannot_claim_publication_or_freshness(self):
        for key in ("persisted_evidence", "live_freshness_attested", "action_authorized"):
            with self.subTest(key=key):
                data = self.measurement() | {key: True}
                with self.assertRaisesRegex(ValueError, "unexpected measurement scope"):
                    self.combined(lambda _: dict(data, binding_sha256=canonical_sha(data)))

    def test_core_restart_during_measurement_is_rejected(self):
        states = iter([self.cid, self.cid, "e" * 64])
        data = self.measurement()
        with self.assertRaisesRegex(ValueError, "live Core changed"):
            self.combined(lambda _: dict(data, binding_sha256=canonical_sha(data)),
                          identity=lambda: next(states))
