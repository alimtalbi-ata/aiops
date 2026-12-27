"""Dedicated observed DB credential fence: never fall back to DATABASE_URL."""
import os
import unittest
from unittest.mock import patch
from observed_db import observed_reader_db, observed_writer_db
from observed_scope import AdmissionDenied


class ObservedDbTests(unittest.TestCase):
    def test_missing_writer_never_falls_back_to_owner(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://owner@localhost/db"}, clear=True):
            with self.assertRaises(AdmissionDenied):
                with observed_writer_db():
                    self.fail("unexpected database access")

    def test_missing_reader_never_falls_back_to_owner(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://owner@localhost/db"}, clear=True):
            with self.assertRaises(AdmissionDenied):
                with observed_reader_db():
                    self.fail("unexpected database access")


if __name__ == "__main__":
    unittest.main()
