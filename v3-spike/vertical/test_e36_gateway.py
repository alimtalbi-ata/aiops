import os
import unittest
import importlib.util

from pathlib import Path
from unittest.mock import patch


class E36GatewayTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parent.parent / \
            "kit" / "gamma-container.py"

        spec = importlib.util.spec_from_file_location(
            "e36_gamma_gateway", path
        )

        cls.gateway = importlib.util.module_from_spec(spec)

        with patch.dict(
            os.environ,
            {"AIOPS_INTERNAL_TOKEN": "a" * 64}
        ):
            spec.loader.exec_module(cls.gateway)

    def setUp(self):
        self.env = {
            "AIOPS_V3_GAMMA_CONTAINER_LAB": "1",
            "AIOPS_V3_GAMMA_E36_LAB": "1",
            "AIOPS_V3_E36_EVIDENCE_READBACK": "1"
        }

        self.base = (
            "/internal/evidence/e36/"
            + "RUN-" + "A" * 16
            + "/EVD-" + "B" * 16
        )

        self.path = self.base + "?offset=0&limit=16384"

    def allowed(
        self, path=None, host="evidence",
        method="GET", history=False, env=None
    ):
        with patch.dict(
            os.environ,
            self.env if env is None else env,
            clear=True
        ):
            return self.gateway.e36_evidence_allowed(
                host,
                method,
                self.path if path is None else path,
                history
            )

    def test_exact_route(self):
        self.assertTrue(self.allowed())

    def test_disabled_default(self):
        self.assertFalse(self.allowed(env={}))

    def test_each_flag_required(self):
        for key in self.env:
            with self.subTest(key=key):
                self.assertFalse(self.allowed(
                    env={**self.env, key: "0"}
                ))

    def test_read_only(self):
        for method in ("POST", "PUT", "DELETE"):
            self.assertFalse(self.allowed(method=method))

    def test_evidence_service_only(self):
        for host in ("core", "twin", "policy"):
            self.assertFalse(self.allowed(host=host))

    def test_historical_profile_refused(self):
        self.assertFalse(self.allowed(history=True))

    def test_invalid_bounds(self):
        for query in (
            "?offset=-1&limit=1",
            "?offset=10485761&limit=1",
            "?offset=0&limit=0",
            "?offset=0&limit=16385",
            "?offset=00&limit=1"
        ):
            self.assertFalse(self.allowed(
                path=self.base + query
            ))

    def test_maximum_bounds(self):
        self.assertTrue(self.allowed(
            path=self.base +
            "?offset=10485760&limit=16384"
        ))

    def test_extra_parameters_refused(self):
        self.assertFalse(self.allowed(
            path=self.path + "&extra=1"
        ))

    def test_duplicate_parameters_refused(self):
        self.assertFalse(self.allowed(
            path=self.path + "&offset=1"
        ))

    def test_encoded_path_refused(self):
        self.assertFalse(self.allowed(
            path=self.path.replace("/e36/", "/%6536/")
        ))

    def test_invalid_run_refused(self):
        self.assertFalse(self.allowed(
            path=self.path.replace(
                "RUN-" + "A" * 16,
                "RUN-CI-CONTEXT"
            )
        ))


if __name__ == "__main__":
    unittest.main(verbosity=2)
