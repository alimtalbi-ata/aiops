"""Receiver job boundary only; no real backend or new action."""
import json
import unittest
from unittest.mock import Mock

from dependency_cache_native_job import run_private_job

SHA = "a"*40
RID = "RUN-"+"A"*16
INC = "INC-CI-INGEST-"+"b"*32
PIN = "11111111-2222-4444-8888-111111111111"
INSTALL = "22222222-3333-4444-8888-222222222222"


class PrivateJobTest(unittest.TestCase):
    def setUp(self):
        self.env = dict(AIOPS_V3_E32_NATIVE_RECONCILE_JOB="1",V3_CLIENT_SOURCE_SHA=SHA,
            V3_E32_INSTALLATION_ID=INSTALL,V3_E32_TEMPORAL_RUN_ID=PIN,V3_E32_RUN_ID=RID,
            V3_E32_INCIDENT_ID=INC,V3_LAB_TOKEN="c"*64,AIOPS_INTERNAL_TOKEN="c"*64,
            DATABASE_URL="postgresql://aiops:"+"d"*64+"@postgres:5432/aiops")
        self.pair = [{"source_sha":SHA,"owner_handoff":{"run_id":RID,"incident_id":INC}},
                     {"source_sha":SHA,"run_id":RID,"incident_id":INC,
                      "temporal_history":{"temporal_run_id":PIN}}]
        self.writer = Mock(return_value={"status":"RESOLVED"})

    def read(self, env=None, raw=None, stamp=SHA):
        return run_private_job(json.dumps(self.pair).encode() if raw is None else raw,
                               self.env if env is None else env,stamp,reconcile=self.writer)

    def test_exact_pins_and_single_private_completion(self):
        self.assertEqual(self.read(),{"status":"RESOLVED"})
        args, kw = self.writer.call_args
        self.assertEqual(args,(RID,INC))
        self.assertEqual(kw["installation_id"],INSTALL)
        self.assertEqual(kw["temporal_run_id"],PIN)
        self.assertEqual(kw["env"],{"AIOPS_V3_E32_CANONICAL_RECEIPT_READER":"1","V3_LAB_TOKEN":"c"*64})
        self.assertEqual(kw["read_job_completion"](RID,PIN),tuple(self.pair))
        with self.assertRaises(ValueError):
            kw["read_job_completion"](RID,PIN)

    def test_foreign_profile_and_action_credentials_never_reach_writer(self):
        for changed in ({"DATABASE_URL":"postgresql://foreign"},
                        {"V3_E32_CACHE_ISSUER_TOKEN":"e"*64},
                        {"E32_OWNER_INTERNAL_LAB":"1"},
                        {"V3_E32_TEMPORAL_RUN_ID":RID},
                        {"AIOPS_INTERNAL_TOKEN":"f"*64}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.read(env=self.env|changed)
        with self.assertRaises(ValueError):
            self.read(stamp="f"*40)
        self.writer.assert_not_called()

    def test_duplicate_or_foreign_receipt_never_reaches_writer(self):
        with self.assertRaises(ValueError):
            self.read(raw=b'[{"x":1,"x":2},{}]')
        self.pair[1]["temporal_history"]["temporal_run_id"]=INSTALL
        with self.assertRaises(ValueError):
            self.read()
        self.writer.assert_not_called()
