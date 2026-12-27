"""Enterprise-owned optional database connection factories for observed Evidence.

The observed router must not fall back to the application DATABASE_URL:
that account may own schema objects and bypass role privilege separation.
"""
import os
from contextlib import contextmanager

from observed_scope import AdmissionDenied


@contextmanager
def _observed_db(env_key):
    url = os.environ.get(env_key)
    if not url:
        raise AdmissionDenied("dedicated observed database credential unavailable")
    import psycopg
    with psycopg.connect(url) as conn:
        yield conn


def observed_writer_db():
    return _observed_db("AIOPS_OBSERVED_WRITER_DATABASE_URL")


def observed_reader_db():
    return _observed_db("AIOPS_OBSERVED_READER_DATABASE_URL")
