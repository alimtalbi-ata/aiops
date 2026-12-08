"""Cross-contract tests: real Policy validation, SQLite and Worker schema."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from policy.lab_authority import observed_dependency_readback
from policy.lab_autonomy import digest
from policy.e32_cache_admission import E32CacheAdmissionJournal
from worker.v3_autonomous_contract import validate_dependency_consumption


def fixture():
    rid, inc, target = "RUN-"+"A"*16, "INC-CI-INGEST-"+"2"*32, "3"*32
    kind, resource = "CACHE_CONNECTION_FAILURE", "NODE-CI-ENT-CACHE-PAY"
    aliases = ["O001", "O002", "O003"]
    no = dict(action_authorized=False, production_authorized=False, operational_decision="DENY")
    rows = []
    for i, alias in enumerate(aliases):
        payload = dict(run_id=rid, incident_id=inc, resource=resource,
                       signal=dict(source="event:lab-dependency-preaction",
                                   enterprise=dict(asset_id=resource), phase=alias))
        rows.append(dict(evidence_id=f"EVD-{i:016X}", payload_hash=digest(payload), payload=payload,
                         source="v3-synthetic-ingestion", provenance=dict(synthetic=True,run_id=rid)))
    scoped = dict(incident_type=kind, resource=resource,target_id=target,observation_sha256="4"*64)
    assessment=dict(no, **scoped, classification="SYNTHETIC_DEPENDENCY_PREACTION_MODEL_REVIEW",
                    root_cause="UNKNOWN", confidence=None, state="OBSERVATION_SUPPORTED",
                    persisted_evidence=False, causality_established=False, model_independence_attested=False,
                    worker_action_verified=False, learn_eligible=False,
                    observation_aliases={k: digest(k) for k in aliases},
                    analyst=dict(candidate_id="C001",observation_aliases=aliases,verdict="SELECT_CANDIDATE"),
                    critic=dict(candidate_id="C001",observation_aliases=aliases,verdict="AGREE_CANDIDATE"),
                    invocations=[dict(role=role, model=role, status="VALIDATED", prompt_version="E32_V1",
                                      request_count=1,retry_count=0) for role in ("ANALYST","CRITIC")])
    assessment["review_sha256"] = digest(assessment)
    b = dict(no, classification="SYNTHETIC_E32_REVIEW_EVIDENCE_BINDING", run_id=rid,
             incident_id=inc, target_id=target, observation_sha256=scoped["observation_sha256"],
             root_cause="UNKNOWN", state=assessment["state"], review_sha256=assessment["review_sha256"],
             review_persisted=False,live_freshness_attested=False,worker_action_verified=False,
             learn_eligible=False, bindings={k:{i:r[i] for i in ("evidence_id","payload_hash")}
                                             for k,r in zip(aliases,rows)})
    b["binding_sha256"]=digest(b)
    review = "PAI-"+digest([rid,b["review_sha256"]])[:32]
    record = dict(no, review_id=review,receipt_persisted=True, receipt_sha256="5"*64,
                  binding=b, assessment=assessment, live_freshness_attested=False)
    p = dict(no, classification="E32_PRIVATE_ADMISSION_INPUT_ONLY", review_id=review,
             run_id=rid,incident_id=inc,target_id=target,binding_sha256=b["binding_sha256"],
             receipt_sha256=record["receipt_sha256"],observation_sha256=b["observation_sha256"],
             deadline_monotonic_ns=10**14,max_attempts=0)
    live = dict(no, **scoped, classification="SYNTHETIC_DEPENDENCY_REVIEW_INPUT_ONLY",
                fresh_probe=dict(successes=0, failures=5,
                                 samples=[dict(status="UNAVAILABLE",elapsed_ns=1)]*5))
    run=dict(run_id=rid, incident_id=inc, mode="DEMO", scenario_id="CI-INGEST", status="CREATED")
    return dict(prepared=p,snapshot=dict(record=record,live=live)), run, rows


class E32CacheJournalTest(unittest.TestCase):
    def setUp(self):
        self.packet, self.run, self.rows = fixture()
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"policy.sqlite"
        self.enabled=True
        self.open_calls=0
        self.owner_reads=0
        self.edit=lambda packet: packet
        self.rid=self.run["run_id"]
        self.review=self.packet["prepared"]["review_id"]

    def connect(self):
        self.open_calls+=1
        return sqlite3.connect(self.path,timeout=10)

    def owner(self,review):
        self.assertEqual(self.review,review)
        self.owner_reads+=1
        return self.edit(deepcopy(self.packet))

    def journal(self):
        return E32CacheAdmissionJournal(self.connect,self.owner,enabled=lambda:self.enabled,readers=(
            lambda _ : {"run":self.run},lambda _:{"items":self.rows}))

    def test_consumed_policy_record_matches_existing_worker_schema(self):
        j=self.journal()
        old=observed_dependency_readback(self.review,self.owner,readers=j._readers)
        self.assertEqual(old["classification"],"E32_POLICY_READBACK_WITH_FRESHNESS_ONLY")
        self.assertEqual(old["max_attempts"],0)
        grant=j.issue(self.review)
        used=j.consume(**grant,workflow_id=self.rid)
        validate_dependency_consumption(self.run,dict(grant,review_id=self.review,
            plan_sha256=digest(self.packet["prepared"])),used,self.packet["prepared"],"CACHE_CONNECTION_FAILURE")
        self.assertEqual(used["execution_status"],"NOT_EXECUTED")
        self.assertIs(used["production_authorized"],False)
        self.assertIsNotNone(self.journal().read(grant["admission_id"])["consumed_at"])
        with self.assertRaises(ValueError):
            self.journal().consume(**grant,workflow_id=self.rid)

    def test_disabled_opens_no_database(self):
        self.enabled=False
        with self.assertRaises(ValueError):
            self.journal()
        self.assertEqual(self.open_calls,0)

    def test_rejects_broken_canonical_proof(self):
        self.rows[0]["payload"]["signal"]["phase"]="different"
        with self.assertRaisesRegex(ValueError,"foreign or corrupt"):
            self.journal().issue(self.review)

    def test_rejects_disappeared_fault_during_consume(self):
        j=self.journal()
        grant=j.issue(self.review)
        self.packet["snapshot"]["live"]["fresh_probe"]["successes"]=5
        with self.assertRaises(ValueError):
            j.consume(**grant,workflow_id=self.rid)
        self.assertIsNone(j.read(grant["admission_id"])["consumed_at"])

    def test_deadline_change_at_write_boundary_rejects(self):
        j=self.journal()
        def renew(packet):
            if self.owner_reads>=3:
                packet["prepared"]["deadline_monotonic_ns"]+=1
            return packet
        self.edit=renew
        with self.assertRaisesRegex(ValueError,"changed at write boundary"):
            j.issue(self.review)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM lab_admissions").fetchone()[0],0)

    def test_two_parallel_consumers_only_one_wins(self):
        j=self.journal()
        grant=j.issue(self.review)
        def consume():
            try:
                j.consume(**grant,workflow_id=self.rid)
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(lambda _:consume(),range(2)))
        self.assertEqual(sum(result),1)


if __name__=="__main__":
    unittest.main()
