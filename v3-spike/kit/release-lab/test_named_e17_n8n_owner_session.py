"""Offline contract tests for the actual embedded browser session block."""
import ast
import unittest
from unittest.mock import Mock
from named_e17_n8n_capture import SCRIPT


class OwnerSessionTests(unittest.TestCase):
    def exercise(self, initial, after, status=200):
        tree = ast.parse(SCRIPT)
        body = next(n.body for n in tree.body if isinstance(n, ast.With))
        start = next(i for i, n in enumerate(body)
                     if isinstance(n, ast.FunctionDef) and n.name == "has_owner_cookie")
        block = ast.Module(body=body[start:start+3], type_ignores=[])
        ctx = Mock()
        cookie = [{"name": "n8n-auth", "value": "test-only"}]
        ctx.cookies.side_effect = [cookie if initial else [], cookie if after else []]
        ctx.request.post.return_value = Mock(ok=status == 200, status=status)
        phases = []
        env = dict(ctx=ctx, origin="http://127.0.0.1:5678",
                   email="owner@example.com", password="test-only", phase=phases.append)
        error = None
        try:
            exec(compile(block, "<owner-session>", "exec"), env)
        except (AssertionError, RuntimeError) as exc:
            error = exc
        return ctx, phases, error

    def test_existing_session(self):
        ctx, phases, error = self.exercise(True, True)
        ctx.request.post.assert_not_called()
        self.assertIsNone(error)

    def test_native_login(self):
        ctx, phases, error = self.exercise(False, True)
        ctx.request.post.assert_called_once_with(
            "http://127.0.0.1:5678/rest/login",
            data={"emailOrLdapLoginId": "owner@example.com", "password": "test-only"},
            timeout=30000, max_redirects=0)
        self.assertEqual(phases, ["OWNER_LOGIN", "OWNER_LOGIN_SESSION"])
        self.assertIsNone(error)

    def test_http_refusal(self):
        ctx, phases, error = self.exercise(False, False, 401)
        self.assertEqual(ctx.request.post.call_count, 1)
        self.assertIsInstance(error, RuntimeError)
        self.assertEqual(phases[-1], "OWNER_LOGIN_HTTP_401")

    def test_missing_cookie(self):
        ctx, phases, error = self.exercise(False, False)
        self.assertEqual(ctx.request.post.call_count, 1)
        self.assertIsInstance(error, AssertionError)


if __name__ == "__main__":
    unittest.main()
