import unittest
from unittest.mock import patch

from fastapi import HTTPException

from evidence.main import authorize_internal, search


class EvidenceInternalAuthTests(unittest.TestCase):
    def test_missing_server_token_fails_closed(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(HTTPException) as caught:
                authorize_internal("Bearer supplied")
        self.assertEqual(caught.exception.status_code, 503)

    def test_missing_authorization_is_rejected(self):
        with self.assertRaises(HTTPException) as caught:
            authorize_internal(None, "expected-secret")
        self.assertEqual(caught.exception.status_code, 401)

    def test_wrong_scheme_is_rejected(self):
        with self.assertRaises(HTTPException) as caught:
            authorize_internal("Basic expected-secret", "expected-secret")
        self.assertEqual(caught.exception.status_code, 401)

    def test_wrong_token_is_rejected(self):
        with self.assertRaises(HTTPException) as caught:
            authorize_internal("Bearer wrong-secret", "expected-secret")
        self.assertEqual(caught.exception.status_code, 401)

    def test_whitespace_token_is_rejected(self):
        with self.assertRaises(HTTPException) as caught:
            authorize_internal("Bearer expected secret", "expected secret")
        self.assertEqual(caught.exception.status_code, 401)

    def test_valid_bearer_is_accepted(self):
        authorize_internal("bEaReR expected-secret", "expected-secret")


    def test_create_route_rejects_before_database_access(self):
        from evidence.main import In, create
        request = In(source="test", claim="test", confidence=0.0)
        with patch.dict("os.environ", {"AIOPS_INTERNAL_TOKEN": "expected-secret"}):
            with patch("evidence.main.db") as database:
                with self.assertRaises(HTTPException) as caught:
                    create(request, authorization=None)
        self.assertEqual(caught.exception.status_code, 401)
        database.assert_not_called()

    def test_get_route_rejects_before_database_access(self):
        from evidence.main import get
        with patch.dict("os.environ", {"AIOPS_INTERNAL_TOKEN": "expected-secret"}):
            with patch("evidence.main.db") as database:
                with self.assertRaises(HTTPException) as caught:
                    get("EVD-CI-0000000000000000", authorization=None)
        self.assertEqual(caught.exception.status_code, 401)
        database.assert_not_called()

    def test_api_checks_auth_before_database_access(self):
        with patch.dict("os.environ", {"AIOPS_INTERNAL_TOKEN": "expected-secret"}):
            with patch("evidence.main.db") as database:
                with self.assertRaises(HTTPException) as caught:
                    search(authorization=None)
        self.assertEqual(caught.exception.status_code, 401)
        database.assert_not_called()


if __name__ == "__main__":
    unittest.main()
