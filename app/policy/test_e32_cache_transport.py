"""Private route tests with real journal and synthetic LAB source readers."""
from contextlib import contextmanager
import json
import os
import unittest
from contextlib import closing
import sqlite3
from policy.lab_authority import private_read_connect
from unittest.mock import patch

from fastapi.testclient import TestClient
from policy.main import app
from policy.e32_cache_admission import PROFILE
from policy import e32_cache_transport as transport
from policy import test_e32_cache_admission as journal_tests


class E32TransportTest(unittest.TestCase):
    setUp = journal_tests.E32CacheJournalTest.setUp
    connect = journal_tests.E32CacheJournalTest.connect
    owner = journal_tests.E32CacheJournalTest.owner
    journal = journal_tests.E32CacheJournalTest.journal
    def env(self):
        return {
            "AIOPS_LAB_AUTONOMY_PROFILE": PROFILE,
            "AIOPS_V3_E32_CACHE_ADMISSION": "1",
            "AIOPS_V3_E32_POLICY_READBACK": "1",
            "AIOPS_INTERNAL_TOKEN": "f" * 64,
            transport.ISSUER: "a" * 64, transport.CONSUMER: "b" * 64,
            transport.OWNER_READ: "c" * 64, transport.OWNER_RECEIPT: "d" * 64,
        }

    @contextmanager
    def client(self, env):
        dispatch = transport.dispatch_e32
        def local(path, auth, raw):
            return dispatch(path, auth, raw, env=env, factory=lambda _: self.journal())
        with patch.dict(os.environ, env, clear=True), patch.object(transport, "dispatch_e32", local):
            yield TestClient(app)

    @staticmethod
    def header(token):
        return {"authorization":"Bearer "+token*64}

    def test_api_round_trip_never_claims_an_action(self):
        with self.client(self.env()) as client:
            disabled_schema=client.get("/openapi.json").json()["paths"]
            self.assertNotIn(transport.ISSUE,disabled_schema)
            issue=client.post(transport.ISSUE,headers=self.header("a"),json={"review_id":self.review})
            self.assertEqual(issue.status_code,200)
            body=issue.json()|{"workflow_id":self.rid}
            consume=client.post(transport.CONSUME,headers=self.header("b"),json=body)
            self.assertEqual(consume.status_code,200)
            self.assertEqual(consume.json()["execution_status"],"NOT_EXECUTED")
            self.assertFalse(consume.json()["production_authorized"])
            self.assertEqual(client.post(transport.CONSUME,headers=self.header("b"),json=body).status_code,409)

    def test_other_profiles_and_missing_switches_leave_database_closed(self):
        for key in ("AIOPS_LAB_AUTONOMY_PROFILE","AIOPS_V3_E32_CACHE_ADMISSION","AIOPS_V3_E32_POLICY_READBACK"):
            with self.subTest(key=key):
                env=self.env()
                del env[key]
                with self.client(env) as client:
                    res=client.post(transport.ISSUE,headers=self.header("a"),json={"review_id":self.review})
                    self.assertEqual(res.status_code,404)
        self.assertEqual(self.open_calls,0)

    def test_owner_token_and_wrong_role_do_not_open_database(self):
        with self.client(self.env()) as client:
            for role in ("b","c","f"):
                with self.subTest(role=role):
                    res=client.post(transport.ISSUE,headers=self.header(role),json={"review_id":self.review})
                    self.assertEqual(res.status_code,401)
            res=client.post(transport.CONSUME,headers=self.header("a"),json={})
            self.assertEqual(res.status_code,401)
        self.assertEqual(self.open_calls,0)

    def test_bodies_are_closed_and_bounded(self):
        raw=json.dumps({"review_id":self.review})[:-1]+',"review_id":"duplicate"}'
        h=self.header("a")|{"content-type":"application/json"}
        with self.client(self.env()) as client:
            for body in (raw, '{"unknown":"field"}', '[]'):
                res=client.post(transport.ISSUE,headers=h,content=body)
                self.assertEqual(res.status_code,422)
            self.assertEqual(client.post(transport.ISSUE,headers=h,content="x"*4097).status_code,413)
            self.assertEqual(client.post(transport.ISSUE,headers=self.header("a"),content="x").status_code,415)
        self.assertEqual(self.open_calls,0)

    def test_reused_credentials_refused_before_journal_factory(self):
        for key in (transport.CONSUMER,transport.OWNER_READ,"AIOPS_INTERNAL_TOKEN","V3_CAPACITY_CONSUMER_TOKEN"):
            e=self.env()
            e[key]=e[transport.ISSUER]
            with self.subTest(key=key),self.client(e) as client:
                self.assertEqual(client.post(transport.ISSUE,headers=self.header("a"),
                                  json={"review_id":self.review}).status_code,503)
        self.assertEqual(self.open_calls,0)


    def test_owner_get_reloads_exact_persisted_receipt_without_write_roles(self):
        env=self.env()
        j=self.journal()
        grant=j.issue(self.review)
        expected=grant["admission_id"]
        # The real read-only connector expects the existing production-style
        # basename and metadata; configure it only for this disposable fixture.
        path=self.path.parent/"admissions.sqlite3"
        self.path.rename(path)
        path.chmod(0o600)
        self.path=path
        reader=lambda aid:transport.read_cache_admission(aid,connect=lambda:private_read_connect(path.parent))
        dispatch=transport.dispatch_e32_read
        def local(aid,auth):
            return dispatch(aid,auth,env=env,reader=reader)
        with patch.dict(os.environ,env,clear=True),patch.object(transport,"dispatch_e32_read",local):
            client=TestClient(app)
            for role in ("a","b","c","f"):
                self.assertEqual(client.get(transport.READ+expected,headers=self.header(role)).status_code,401)
            self.assertEqual(client.get(transport.READ+"foreign",headers=self.header("d")).status_code,422)
            pending=client.get(transport.READ+expected,headers=self.header("d"))
            self.assertEqual(pending.status_code,200)
            self.assertEqual(pending.json()["classification"],"E32_CACHE_POLICY_ISSUED_ONLY")
            self.assertIsNone(pending.json()["consumed_at"])
            used=j.consume(**grant,workflow_id=self.rid)
            reloaded=client.get(transport.READ+expected,headers=self.header("d"))
            self.assertEqual(reloaded.status_code,200)
            self.assertEqual(reloaded.json(),used)
            self.assertEqual(reloaded.json()["execution_status"],"NOT_EXECUTED")
        with closing(private_read_connect(path.parent)) as con:
            self.assertEqual(con.execute("PRAGMA query_only").fetchone()[0],1)
            with self.assertRaises(sqlite3.OperationalError):
                con.execute("DELETE FROM lab_admissions")

    def test_no_database_created_by_owner_reader(self):
        with self.assertRaises(FileNotFoundError):
            private_read_connect(self.path.parent)
        self.assertEqual(list(self.path.parent.iterdir()),[])
