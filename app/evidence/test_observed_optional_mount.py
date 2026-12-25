"""Import smoke test for the actual Enterprise Evidence FastAPI application."""
import importlib
import os
import unittest
from unittest.mock import patch


class OptionalMountTests(unittest.TestCase):
    def test_default_no_observed_routes(self):
        with patch.dict(os.environ, {"AIOPS_OBSERVED_HTTP_ENABLED": "0"}):
            from evidence import main
            module = importlib.reload(main)
            paths = [route.path for route in module.app.routes if hasattr(route, 'path')]
            self.assertNotIn("/internal/observed-evidence", paths)

    def test_explicit_opt_in_mounts_routes(self):
        with patch.dict(os.environ, {"AIOPS_OBSERVED_HTTP_ENABLED": "1"}):
            from evidence import main
            module = importlib.reload(main)
            paths = [route.path for route in module.app.routes if hasattr(route, 'path')]
            self.assertIn("/internal/observed-evidence", paths)
            self.assertIn("/internal/observed-evidence/{tenant_id}/{run_id}/{external_id}", paths)


if __name__ == "__main__":
    unittest.main()
