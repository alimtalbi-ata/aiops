"""Local adapter contract only; real PostgreSQL qualification is separate."""
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch


@dataclass
class Scope:
    run_id: str = "run"
    incident_id: str = "incident"
    tenant: str = "tenant"
    issuer: str = "issuer"
    audience: str = "audience"
    subject: str = "subject"
    context_sha256: str = "context"


class ReadAdapterTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.c = Mock()
        self.c.execute.return_value.fetchone.return_value = (1000, False, "P1")
        self.owner = Mock(return_value=("tenant", "digest"))

        @contextmanager
        def db():
            yield self.c

        mocks = {
            "core.v3_e17_lab_ownership": types.SimpleNamespace(_read=self.owner),
            "portal.e17_read_permission": types.SimpleNamespace(
                READ_PERMISSION="e17:read", ReadGrant=lambda *args: args, ReadScope=Scope),
            "shared.db": types.SimpleNamespace(db=db),
        }
        path = Path(__file__).resolve().parents[1] / "app/portal/e17_core_read_source.py"
        spec = importlib.util.spec_from_file_location("_e17_read_source_test", path)
        self.m = importlib.util.module_from_spec(spec)
        stack.enter_context(patch.dict(sys.modules, {**mocks, spec.name: self.m}))
        spec.loader.exec_module(self.m)

    def test_exact_result_and_minimal_projection(self):
        scope = Scope()
        self.assertEqual(self.m.read_grant(scope), (scope, "e17:read", 1000, False))
        self.assertEqual(self.m.read_dossier(scope),
                         self.m.DossierSummary("run", "incident", "P1"))
        calls = self.c.execute.call_args_list
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[0].args, ("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY",))
        self.assertEqual(calls[1].args[1], ("run", "incident", "tenant", "issuer",
                                           "audience", "subject", "context"))
        for predicate in ("g.permission='e17:read'", "g.revoked IS FALSE", "clock_timestamp()"):
            self.assertIn(predicate, calls[1].args[0])
        self.assertNotIn("decision_grants", calls[1].args[0])
        self.owner.assert_called_with(self.c, "incident", "run")

    def test_wrong_owner_or_missing_grant_never_returns_dossier(self):
        self.owner.return_value = ("other", "digest")
        self.assertIsNone(self.m.read_dossier(Scope()))
        self.assertEqual(self.c.execute.call_count, 1)
        self.owner.return_value = ("tenant", "digest")
        for value in (None, (1000, True, "P1"), (1000, False, "unexpected")):
            self.c.execute.return_value.fetchone.return_value = value
            self.assertIsNone(self.m.read_dossier(Scope()))

    def test_unavailable_store_never_returns_grant(self):
        self.c.execute.side_effect = OSError("test database unavailable")
        with self.assertRaises(OSError):
            self.m.read_grant(Scope())
