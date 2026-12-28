import os
import tempfile
import unittest

from unittest.mock import patch

from ai_runtime import AdvisoryRuntime
from ai_invocation_ledger import InvocationLedger
from test_e36_runtime import lab_pair


class E36V2RuntimeTests(unittest.TestCase):

    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)

        self.clock = InvocationLedger(self.root.name).clock

        a, c = lab_pair()
        self.providers = {"analyst": a, "critic": c}

        self.env = {
            "AIOPS_V3_GAMMA_CONTAINER_LAB": "1",
            "AIOPS_V3_GAMMA_E36_LAB": "1",
            "AIOPS_V3_E36_EVIDENCE_READBACK": "1",
            "AIOPS_INTERNAL_TOKEN": "a" * 64
        }

    def runtime(self, **overrides):
        env = {**self.env, **overrides}

        with patch.dict(os.environ, env, clear=True):
            return AdvisoryRuntime(
                self.clock, self.providers
            )

    def test_metadata_default(self):
        runtime = self.runtime()

        self.assertTrue(runtime.include_e36)
        self.assertFalse(runtime.include_e36_technical)

    def test_explicit_technical_activation(self):
        runtime = self.runtime(
            AIOPS_V3_GAMMA_E36_TECHNICAL_LAB="1"
        )

        self.assertTrue(runtime.include_e36)
        self.assertTrue(runtime.include_e36_technical)

    def test_invalid_mode_refused(self):
        for value in ("true", "2", "-1", ""):
            with self.subTest(value=value):
                with self.assertRaisesRegex(
                    ValueError, "invalid E36 technical runtime mode"
                ):
                    self.runtime(
                        AIOPS_V3_GAMMA_E36_TECHNICAL_LAB=value
                    )

    def test_e36_required(self):
        with self.assertRaisesRegex(
            ValueError, "requires E36 LAB"
        ):
            self.runtime(
                AIOPS_V3_GAMMA_E36_LAB="0",
                AIOPS_V3_GAMMA_E36_TECHNICAL_LAB="1"
            )

    def test_container_required(self):
        with self.assertRaises(ValueError):
            self.runtime(
                AIOPS_V3_GAMMA_CONTAINER_LAB="0",
                AIOPS_V3_GAMMA_E36_TECHNICAL_LAB="1"
            )

    def test_readback_required(self):
        with self.assertRaises(ValueError):
            self.runtime(
                AIOPS_V3_E36_EVIDENCE_READBACK="0",
                AIOPS_V3_GAMMA_E36_TECHNICAL_LAB="1"
            )

    def test_token_required(self):
        with self.assertRaises(ValueError):
            self.runtime(
                AIOPS_INTERNAL_TOKEN="",
                AIOPS_V3_GAMMA_E36_TECHNICAL_LAB="1"
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
