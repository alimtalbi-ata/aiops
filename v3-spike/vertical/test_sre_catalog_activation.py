import unittest
from sre_catalog_activation import project

class ActivationTests(unittest.TestCase):
    resource = "NODE-CI-ENT-POD-PAY"

    def test_boundary(self):
        self.assertEqual(project(self.resource, 4, 5)["references"], [])
        for tick in (5, 6):
            row = project(self.resource, tick, 5)
            self.assertEqual(len(row["references"]), 1)
            self.assertFalse(row["runtime_registered"])
            self.assertEqual(row["operational_decision"], "DENY")

    def test_invalid_ticks(self):
        for tick in (0, -1, True, "5", None):
            for pair in ((tick, 5), (5, tick)):
                with self.assertRaises(ValueError):
                    project(self.resource, *pair)

    def test_deterministic(self):
        self.assertEqual(project(self.resource, 5, 5), project(self.resource, 5, 5))

    def test_pinned_provenance(self):
        from enterprise_context import digest
        ref = project(self.resource, 5, 5)["references"][0]
        self.assertEqual(ref["source_revision"], "22aeaa9a0ee1c0ad96a34e54c868872f15473e65")
        self.assertEqual(ref["source_blob_sha1"], "c71c9358d20efb2127205ca59247c73df1e9f363")
        self.assertEqual(ref["source_path"], "skills/k8s-pod-crash-triage/SKILL.md")
        self.assertFalse(ref["observed_evidence"])
        self.assertEqual(ref["sha256"], digest({k:v for k,v in ref.items() if k != "sha256"}))
        changed = {k:v for k,v in ref.items() if k != "sha256"}
        changed["source_revision"] = "0"*40
        self.assertNotEqual(ref["sha256"], digest(changed))
        self.assertEqual(project(self.resource, 4, 5)["references"], [])

    def test_persistent_registration(self):
        from tempfile import TemporaryDirectory
        from contextlib import closing
        from enterprise_clock import EnterpriseClock
        from sre_catalog_activation import persist_candidate
        with TemporaryDirectory() as root:
            clock = EnterpriseClock(root)
            with self.assertRaises(ValueError):
                persist_candidate(clock, self.resource)
            clock.advance(1, lambda _: self.fail("unexpected publication"))
            before = clock.document_catalog()
            first = persist_candidate(clock, self.resource)
            self.assertEqual(first["activation_tick"], 2)
            self.assertFalse(first["runtime_registered"])
            reopened = EnterpriseClock(root)
            self.assertEqual(persist_candidate(reopened, self.resource), first)
            self.assertEqual(reopened.document_catalog(), before)
            with closing(reopened.connect()) as db, db:
                db.execute("UPDATE sre_candidate_activation SET payload_hash=?", ("0"*64,))
            with self.assertRaises(ValueError):
                persist_candidate(reopened, self.resource)

    def test_historical_readback(self):
        from tempfile import TemporaryDirectory
        from contextlib import closing
        from enterprise_clock import EnterpriseClock
        from sre_catalog_activation import persist_candidate, read_candidates
        with TemporaryDirectory() as root:
            clock = EnterpriseClock(root)
            clock.advance(1, lambda _: self.fail("unexpected publication"))
            before = read_candidates(clock, self.resource, 1)
            self.assertEqual(before["references"], [])
            persist_candidate(clock, self.resource)
            self.assertEqual(read_candidates(clock, self.resource, 1), before)
            with self.assertRaises(ValueError):
                read_candidates(clock, self.resource, 2)
            clock.advance(2, lambda _: self.fail("unexpected publication"))
            reader = EnterpriseClock.open_historical(root)
            after = read_candidates(reader, self.resource, 2)
            self.assertEqual(len(after["references"]), 1)
            self.assertEqual(after["operational_decision"], "DENY")
            self.assertEqual(read_candidates(reader, self.resource, 1), before)
            self.assertEqual(read_candidates(reader, "NODE-CI-ENT-K8S-PAR", 2)["references"], [])
            with closing(clock.connect()) as db, db:
                db.execute("UPDATE sre_candidate_activation SET payload_hash=?", ("0"*64,))
            with self.assertRaises(ValueError):
                read_candidates(reader, self.resource, 2)

    def test_excerpt_approval(self):
        from unittest.mock import patch
        from sre_catalog_activation import approved_excerpts
        from sre_skill_candidate import candidate
        row = candidate(self.resource)
        projection = {"references":[row],"sha256":"a"*64}
        key = (self.resource,row["id"],row["version"],row["sha256"])
        with patch("sre_catalog_activation.read_candidates", return_value=projection):
            with patch("sre_catalog_activation.APPROVED_EXCERPTS", frozenset()):
                self.assertEqual(approved_excerpts(None,self.resource,5)["references"], [])
            with patch("sre_catalog_activation.APPROVED_EXCERPTS", frozenset({key+(6,)})):
                self.assertEqual(approved_excerpts(None,self.resource,5)["references"], [])
                with patch("sre_catalog_activation.verified_approval", return_value=False):
                    self.assertEqual(approved_excerpts(None,self.resource,6)["references"], [])
                with patch("sre_catalog_activation.verified_approval", return_value=True):
                    result = approved_excerpts(None,self.resource,6)
                self.assertEqual(len(result["references"]),1)
                self.assertFalse(result["references"][0]["observed_evidence"])
                self.assertEqual(result["operational_decision"],"DENY")
            for entries in ({key+(0,)},{key+(5,),key+(6,)}):
                with patch("sre_catalog_activation.APPROVED_EXCERPTS", frozenset(entries)):
                    with self.assertRaises(ValueError):
                        approved_excerpts(None,self.resource,6)
            with patch("sre_catalog_activation.APPROVED_EXCERPTS", frozenset({key[:3]+("0"*64,5)})):
                self.assertEqual(approved_excerpts(None,self.resource,6)["references"], [])

    def test_audited_approval(self):
        from tempfile import TemporaryDirectory
        from contextlib import closing
        from unittest.mock import patch
        from enterprise_clock import EnterpriseClock
        from sre_catalog_activation import persist_candidate, record_approval, approved_excerpts
        from sre_skill_candidate import candidate
        row = candidate(self.resource)
        key = (self.resource,row["id"],row["version"],row["sha256"],3)
        with TemporaryDirectory() as root:
            clock = EnterpriseClock(root)
            clock.advance(1, lambda _: self.fail("unexpected publication"))
            persist_candidate(clock,self.resource)
            clock.advance(2, lambda _: self.fail("unexpected publication"))
            with patch("sre_catalog_activation.APPROVED_EXCERPTS", frozenset()):
                with self.assertRaises(ValueError):
                    record_approval(clock,self.resource)
            with patch("sre_catalog_activation.APPROVED_EXCERPTS", frozenset({key})):
                receipt = record_approval(clock,self.resource)
                self.assertEqual(receipt["effective_tick"],3)
                self.assertEqual(approved_excerpts(clock,self.resource,2)["references"],[])
                def publish(_):
                    return {"production_authorized":False,"core":{"run":{"mode":"DEMO","run_id":"RUN-"+"A"*16,"incident_id":"INC-CI-INGEST-"+"a"*32}},
                            "stored_evidence":[{"evidence_id":str(i),"payload_hash":"a"*64} for i in range(4)]}
                clock.advance(3,publish)
                reader = EnterpriseClock.open_historical(root)
                self.assertEqual(len(approved_excerpts(reader,self.resource,3)["references"]),1)
                with closing(clock.connect()) as db, db:
                    db.execute("UPDATE sre_approval_receipt SET payload_hash=?",("0"*64,))
                with self.assertRaises(ValueError):
                    approved_excerpts(reader,self.resource,3)
                with closing(clock.connect()) as db, db:
                    db.execute("DELETE FROM sre_approval_receipt")
                self.assertEqual(approved_excerpts(reader,self.resource,3)["references"],[])


    def test_reviewed_lab_tuples(self):
        from tempfile import TemporaryDirectory
        from enterprise_clock import EnterpriseClock
        from sre_catalog_activation import APPROVED_EXCERPTS, persist_candidate, record_approval, approved_excerpts
        from sre_skill_candidate import candidate
        resources=("NODE-CI-ENT-K8S-PAR","NODE-CI-ENT-POD-PAY")
        expected=frozenset((r,candidate(r)["id"],1,candidate(r)["sha256"],3) for r in resources)
        self.assertEqual(APPROVED_EXCERPTS,expected)
        with TemporaryDirectory() as root:
            clock=EnterpriseClock(root)
            clock.advance(1,lambda _: self.fail("unexpected publication"))
            for r in resources:
                persist_candidate(clock,r)
                with self.assertRaises(ValueError):
                    record_approval(clock,r)
            clock.advance(2,lambda _: self.fail("unexpected publication"))
            for r in resources:
                self.assertEqual(approved_excerpts(clock,r,2)["references"],[])
                self.assertEqual(record_approval(clock,r)["effective_tick"],3)
                self.assertEqual(approved_excerpts(clock,r,2)["references"],[])
            def publish(_):
                return {"production_authorized":False,"core":{"run":{"mode":"DEMO","run_id":"RUN-"+"A"*16,"incident_id":"INC-CI-INGEST-"+"a"*32}},
                        "stored_evidence":[{"evidence_id":str(i),"payload_hash":"a"*64} for i in range(4)]}
            clock.advance(3,publish)
            reader=EnterpriseClock.open_historical(root)
            for r in resources:
                refs=approved_excerpts(reader,r,3)["references"]
                self.assertEqual(len(refs),1)
                self.assertEqual(refs[0]["sha256"],candidate(r)["sha256"])
                self.assertIs(refs[0]["observed_evidence"],False)
                self.assertEqual(approved_excerpts(reader,r,2)["references"],[])
