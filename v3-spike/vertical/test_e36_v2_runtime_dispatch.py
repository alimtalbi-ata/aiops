import unittest
from unittest.mock import patch

import test_e36_runtime as fixture


class E36V2DispatchTests(unittest.TestCase):

    def setUp(self):
        self.fixture = fixture.E36RuntimeTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def prepared(self, technical=True):
        runtime, history = self.fixture.prepared()

        runtime.include_e36_technical = technical

        return runtime, history

    def test_v2_forwarded_to_ledger(self):
        runtime, history = self.prepared()
        retrieved = []

        with patch(
            "e36_runtime_bridge.collect_for_rag",
            return_value=retrieved
        ) as collect:
            result = runtime.execute(lambda: history)

        collect.assert_called_once_with(
            history, 18112, "T" * 48
        )

        runtime.ledger.execute_rag.assert_called_once()

        kwargs = runtime.ledger.execute_rag.call_args.kwargs

        self.assertIs(kwargs["e36_technical"], True)
        self.assertIs(kwargs["e36_retrieved"], retrieved)
        self.assertIs(kwargs["router"], runtime.router)

        self.assertEqual(result["operational_decision"], "DENY")
        self.assertIs(result["production_authorized"], False)
        self.assertFalse(runtime.lock.locked())

    def test_v1_unchanged(self):
        runtime, history = self.prepared(False)

        with patch(
            "e36_runtime_bridge.collect_for_rag",
            return_value=[]
        ):
            runtime.execute(lambda: history)

        kwargs = runtime.ledger.execute_rag.call_args.kwargs

        self.assertNotIn("e36_technical", kwargs)
        self.assertIn("e36_retrieved", kwargs)

    def test_collection_failure_blocks_v2(self):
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
        self.assertFalse(runtime.lock.locked())

    def test_v2_without_e36_refused(self):
        runtime, history = self.fixture.prepared(False)
        runtime.include_e36_technical = True

        with patch(
            "e36_runtime_bridge.collect_for_rag"
        ) as collect:
            with self.assertRaises(ValueError):
                runtime.execute(lambda: history)

        collect.assert_not_called()
        runtime.ledger.execute_rag.assert_not_called()
        self.assertFalse(runtime.lock.locked())


if __name__ == "__main__":
    unittest.main(verbosity=2)
