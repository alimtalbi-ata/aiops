"""Disposable PostgreSQL fixture; tests the read-only authority, not intake."""
import json
import os
import unittest
from core.v3_storage_lab_run_source import read_storage_selection, SOURCE, BINDING
from shared.db import db

RID="RUN-2222222222222222"
INC="INC-STORAGE-FIXTURE"
SCENARIO="SAN_REPLICATION_LAG"
BODY={"classification":BINDING,"scenario_id":SCENARIO,"sim_run_id":"RUN-1111111111111111",
      "simulator_instance":"11111111-2222-4444-8888-111111111111","revision":2,
      "profile":"powermax","target":"lab-array-01","input_sha256":"a"*64}


@unittest.skipUnless(os.environ.get("AIOPS_STORAGE_CORE_FIXTURE") == "1", "isolated fixture only")
class StorageAuthority(unittest.TestCase):
    def setUp(self):
        if not (os.environ.get("GITHUB_ACTIONS")=="true"
                and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
                and os.environ.get("DATABASE_URL")=="postgresql:///aiops_storage_core_fixture"):
            raise RuntimeError("expected disposable GitHub runner database")
        with db() as c:
            c.execute("delete from aiops.runs where run_id=%s",(RID,))
            c.execute("delete from aiops.incidents where incident_id=%s",(INC,))
            c.execute("""insert into aiops.incidents(incident_id,external_id,title,severity,state,opened_at,source,synthetic,payload)
                         values(%s,'STORAGE-FIXTURE','Synthetic Storage fixture','P3','OPEN',now(),%s,true,%s)""",
                      (INC,SOURCE,json.dumps(BODY)))
            c.execute("""insert into aiops.runs(run_id,incident_id,mode,scenario_id,status,idempotency_key)
                         values(%s,%s,'DEMO',%s,'CREATED','storage-core-fixture')""",(RID,INC,SCENARIO))

    def test_reads_only_pinned_fields_without_run_event_or_evidence(self):
        wanted={k:v for k,v in BODY.items() if k!="classification"}
        actual=read_storage_selection(RID)
        self.assertEqual(actual,dict(wanted,run_id=RID,incident_id=INC,version=1,
                                     mode="DEMO",status="CREATED",synthetic=True))
        self.assertEqual(read_storage_selection(RID),actual)
        with db() as c:
            self.assertEqual(c.execute("select count(*) from aiops.runs").fetchone(),(1,))
            self.assertEqual(c.execute("select count(*) from aiops.run_events").fetchone(),(0,))
            self.assertEqual(c.execute("select count(*) from aiops.evidence").fetchone(),(0,))

    def test_refuses_foreign_incident_and_live_run(self):
        with self.assertRaisesRegex(ValueError,"storage_run_not_found"):
            read_storage_selection("RUN-9999999999999999")
        with db() as c:
            c.execute("update aiops.runs set mode='LIVE' where run_id=%s",(RID,))
        with self.assertRaisesRegex(ValueError,"unqualified_storage_core_run"):
            read_storage_selection(RID)

    def test_refuses_stored_binding_wrong_scenario_missing_hash_or_local_run_alias(self):
        for changed in ({**BODY,"scenario_id":"NAS_SNAPSHOT_FAILURE"},
                        {k:v for k,v in BODY.items() if k!="input_sha256"},
                        {**BODY,"sim_run_id":RID}):
            with self.subTest(changed=changed), db() as c:
                c.execute("update aiops.incidents set payload=%s where incident_id=%s",(json.dumps(changed),INC))
            with self.assertRaisesRegex(ValueError,"unqualified_storage_core_binding"):
                read_storage_selection(RID)


if __name__=="__main__":
    unittest.main()
