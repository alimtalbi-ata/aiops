import os
import unittest
import tempfile

from unittest.mock import patch, Mock

from ai_runtime import AdvisoryRuntime
from ai_invocation_ledger import InvocationLedger
from dgx_fallback_router import lab_pair


class E36RuntimeTests(unittest.TestCase):

    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)

        self.clock = InvocationLedger(
            self.root.name
        ).clock

        a, c = lab_pair()
        self.providers = {
            "analyst": a,
            "critic": c
        }

        self.env = {
            "AIOPS_V3_GAMMA_E36_LAB": "1",
            "AIOPS_V3_GAMMA_CONTAINER_LAB": "1",
            "AIOPS_V3_E36_EVIDENCE_READBACK": "1",
            "AIOPS_INTERNAL_TOKEN": "T" * 48
        }

    def runtime(self, env):
        with patch.dict(os.environ, env, clear=True):
            return AdvisoryRuntime(
                self.clock, self.providers
            )

    def prepared(self, enabled=True):
        runtime = self.runtime(
            self.env if enabled else {}
        )

        runtime.ledger = Mock()

        history = {
            "run_ids": ["RUN-" + "A" * 16]
        }

        result = {
            "review_id": "AI-" + "a" * 32,
            "receipt_sha256": "a" * 64,
            "assessment": {"invocations": []}
        }

        runtime.ledger.execute_rag.return_value = result

        runtime.ledger.read.return_value = {
            "receipt_sha256": result["receipt_sha256"],
            "record": {
                "invocations": [],
                "run_ids": history["run_ids"]
            }
        }

        return runtime, history

    def test_disabled_by_default(self):
        runtime = self.runtime({})
        self.assertFalse(runtime.include_e36)
        self.assertIsNone(runtime._e36_token)

    def test_explicit_activation(self):
        runtime = self.runtime(self.env)
        self.assertTrue(runtime.include_e36)

    def test_invalid_mode(self):
        for value in ("true", "yes", "2", ""):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.runtime({
                        **self.env,
                        "AIOPS_V3_GAMMA_E36_LAB": value
                    })

    def test_container_required(self):
        with self.assertRaises(ValueError):
            self.runtime({
                **self.env,
                "AIOPS_V3_GAMMA_CONTAINER_LAB": "0"
            })

    def test_readback_required(self):
        with self.assertRaises(ValueError):
            self.runtime({
                **self.env,
                "AIOPS_V3_E36_EVIDENCE_READBACK": "0"
            })

    def test_invalid_token(self):
        for token in ("", "short", "T" * 257, " " * 48):
            with self.subTest(length=len(token)):
                with self.assertRaises(ValueError):
                    self.runtime({
                        **self.env,
                        "AIOPS_INTERNAL_TOKEN": token
                    })

    def test_legacy_does_not_collect(self):
        runtime, history = self.prepared(False)

        with patch(
            "e36_runtime_bridge.collect_for_rag"
        ) as collect:
            runtime.execute(lambda: history)

        collect.assert_not_called()

        self.assertNotIn(
            "e36_retrieved",
            runtime.ledger.execute_rag.call_args.kwargs
        )

    def test_collection_forwarded_once(self):
        runtime, history = self.prepared()
        retrieved = []

        with patch(
            "e36_runtime_bridge.collect_for_rag",
            return_value=retrieved
        ) as collect:

            response = runtime.execute(lambda: history)

        collect.assert_called_once_with(
            history, 18112, "T" * 48
        )

        runtime.ledger.execute_rag.assert_called_once()

        self.assertIs(
            runtime.ledger.execute_rag.call_args.kwargs[
                "e36_retrieved"
            ],
            retrieved
        )

        self.assertEqual(
            response["operational_decision"], "DENY"
        )
        self.assertIs(
            response["production_authorized"], False
        )
        self.assertFalse(runtime.lock.locked())

    def test_collection_failure_stops_inference(self):
        runtime, history = self.prepared()

        with patch(
            "e36_runtime_bridge.collect_for_rag",
            side_effect=ValueError("invalid evidence")
        ):
            with self.assertRaisesRegex(
                ValueError, "invalid evidence"
            ):
                runtime.execute(lambda: history)

        runtime.ledger.execute_rag.assert_not_called()
        runtime.ledger.read.assert_not_called()

        self.assertFalse(runtime.lock.locked())

    def test_busy_runtime_stops_collection(self):
        runtime, history = self.prepared()
        runtime.lock.acquire()

        try:
            with patch(
                "e36_runtime_bridge.collect_for_rag"
            ) as collect:
                with self.assertRaisesRegex(
                    ValueError, "runtime busy"
                ):
                    runtime.execute(lambda: history)

                collect.assert_not_called()

            runtime.ledger.execute_rag.assert_not_called()
        finally:
            runtime.lock.release()

    def test_collection_under_existing_lock(self):
        runtime, history = self.prepared()

        def collect(*args):
            self.assertTrue(runtime.lock.locked())
            return []

        with patch(
            "e36_runtime_bridge.collect_for_rag",
            side_effect=collect
        ):
            runtime.execute(lambda: history)

        self.assertFalse(runtime.lock.locked())

    def test_unverified_receipt_refused(self):
        runtime, history = self.prepared()

        runtime.ledger.read.return_value[
            "receipt_sha256"
        ] = "b" * 64

        with patch(
            "e36_runtime_bridge.collect_for_rag",
            return_value=[]
        ):
            with self.assertRaisesRegex(
                ValueError, "unverified persisted review"
            ):
                runtime.execute(lambda: history)

        self.assertFalse(runtime.lock.locked())


if __name__ == "__main__":
    unittest.main(verbosity=2)
